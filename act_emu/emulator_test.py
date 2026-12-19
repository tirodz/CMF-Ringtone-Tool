"""Exercise a ringtone replacement in a disposable Watch Pro 2 QEMU guest."""
import argparse
from array import array
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import time

import cmf_act
import fwmod
import jx402

PAGE, RAW, BLOCK = 2048, 2112, 64
FIRST = 0x380000 // (PAGE * BLOCK)


def check(condition, why):
    if not condition:
        raise ValueError(why)


def install(virtual, original, edited):
    """Replace only bytes in the emulator's prepared logical SDFS pages."""
    check(len(virtual) == RAW * 65536, 'Unexpected WP2 virtual NAND size')
    check(len(original) == len(edited) == 524096, 'Unexpected SDFS length')
    pages = {}
    for offset in range(0, len(virtual), RAW):
        marker, index, block = struct.unpack_from('<IHH', virtual, offset + PAGE)
        if not FIRST <= block < FIRST + 4:
            continue
        if marker not in ((0xff00ffff, 0xff01ffff) if index == 0 else (0x5500ffff,)):
            continue
        key = (block - FIRST) * BLOCK + index
        check(index < BLOCK and key not in pages, 'Ambiguous virtual NAND mapping')
        pages[key] = offset
    check(len(pages) == 256, 'Missing virtual NAND pages')
    out = bytearray(virtual)
    for i in range(256):
        pos = i * PAGE
        off = pages[i]
        before = original[pos:pos+PAGE]
        check(virtual[off:off+len(before)] == before, 'Virtual NAND differs from stock firmware')
        out[off:off+len(before)] = edited[pos:pos+PAGE]
    extracted = b''.join(out[pages[i]:pages[i]+PAGE] for i in range(256))
    check(extracted[:len(edited)] == edited, 'NAND read-back failed')
    return out


def bank(act, pcm, control):
    # QEMU requires exactly eleven entries. Only the tested stream is audible.
    entries = [(act if not control else bytes(len(act)), pcm)]
    entries += [(bytes([i]) * 64, b'\0\0') for i in range(1, 11)]
    return b'WP2ACT\x01\0' + struct.pack('<I', len(entries)) + b''.join(
        struct.pack('<II', len(encoded), len(samples)//2) + encoded + samples
        for encoded, samples in entries)


def prepare(args):
    stock = jx402.Firmware.open(args.stock)
    data = args.image.read_bytes()
    image = fwmod.Aota(data)
    image.verify()
    check(image.get('TEMP.bin') == stock.aota.get('TEMP.bin'), 'Expected original watch OS')
    inner = fwmod.Aota(fwmod.lzma_unpack(image.get('TEMP.bin')))
    check(inner.get('app.bin') == (args.fixtures/'app.bin').read_bytes(), 'Virtual watch OS mismatch')
    fs = jx402._validate(image)
    changed = [key for key in jx402.SLOTS if fs.get(key) != stock.sdfs.get(key)]
    check(len(changed) == 1, 'Expected a single ringtone replacement')
    slot = changed[0]
    if args.preview:
        check(slot == 'ring5.act', 'Volume previews Ring 5. Build with --slot 5.')
    act = fs.get(slot)
    check(stock.build(slot, act) == data, 'Expected one editor-generated ringtone change')
    pcm = cmf_act.decode(act)
    with gzip.open(args.fixtures / 'nand-defaults.bin.gz', 'rb') as src:
        virtual = src.read(RAW * 65536 + 1)
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    (out / 'nand.bin').write_bytes(install(virtual, stock.sdfs.raw, fs.raw))
    (out / 'bank.bin').write_bytes(bank(act, pcm, args.control))
    (out / 'input.txt').touch()
    (out / 'expected.wav').write_bytes(cmf_act.wav_bytes(pcm))
    report = {'slot': slot, 'image_sha256': hashlib.sha256(data).hexdigest(), 'control': args.control,
              'act_sha256': hashlib.sha256(act).hexdigest(), 'act_bytes': len(act),
              'expected_samples': len(pcm)//2, 'pcm_sha256': hashlib.sha256(pcm).hexdigest()}
    (out / 'run.json').write_text(json.dumps(report, indent=2))


def touch(x, y, end_x=None, end_y=None, steps=12):
    if end_x is None:
        end_x, end_y = x, y
    lines = []
    for i in range(steps):
        px = round(x+(end_x-x)*i/(steps-1))
        py = round(y+(end_y-y)*i/(steps-1))
        lines.append(f't 1 {px} {py}')
    return '\n'.join(lines) + f'\nt 0 {end_x} {end_y}\n'


def sounds_row(screen):
    """Find the speaker icon after the settings list coasts to a stop."""
    header = b'P6\n466 466\n255\n'
    check(screen.startswith(header) and len(screen) == len(header)+466*466*3,
          'Unexpected emulator panel format')
    # The filled speaker at x=46..59 has a narrow cone above and below its centre.
    def bright(x, y):
        return screen[len(header) + 3*(466*y + x)] > 95

    rows = []
    for y in range(120, 384):
        if sum(bright(x, y) for x in range(43, 78)) >= 3:
            if not rows or rows[-1][-1] != y-1:
                rows.append([])
            rows[-1].append(y)
    for group in rows:
        y = group[len(group)//2]
        if (26 <= len(group) <= 30 and all(bright(x, y) for x in (47, 51, 57))
                and not bright(47, y-10) and not bright(47, y+10)):
            return y
    raise ValueError('Sounds row not visible. Check the saved settings panel.')


# Stock 1.0.0.73 with the initialized emulator fixtures, Silent initially on.
PREVIEW = [
    ('clock', touch(233, 50, 233, 370, 25)),
    ('quick-settings', touch(362, 335)),
    ('settings', touch(212, 360, 213, 135, 34)),
    ('sounds-row', None),
    ('sounds', touch(401, 310)),
    ('unmuted', touch(159, 176)),
    ('volume', touch(229, 297, 230, 152, 26)),
]


def measure(out, control, captures):
    log = (out/'uart.log').read_text(errors='replace')
    events = [line for line in log.splitlines() if 'tts_item ring5.act tts_path /NAND:K/' in line]
    check('/NAND:K check ok' in log and events, 'No confirmed Ring 5 preview. Check the guest screens.')
    report = json.loads((out/'run.json').read_text())
    report.update(requests=events, virtual_nand_sha256=hashlib.sha256((out/'nand.bin').read_bytes()).hexdigest(),
                  captured_samples=sum(len(v)//2 for v in captures.values()))
    report['guest_warnings'] = [line for line in log.splitlines() if 'processor (pre=0)' in line or 'wait dac fifo' in line]
    if control:
        check(not captures, 'Unexpected audio without a lookup match')
    else:
        expected = array('h', (out/'expected.wav').read_bytes()[44:])
        check(any(expected), 'Expected clip is silent')
        matches = []
        for epoch, track in captures.items():
            samples = array('h', track)
            check(len(samples) % len(expected) == 0, 'Partial capture')
            for i in range(0, len(samples)-len(expected)+1, len(expected)):
                segment = samples[i:i+len(expected)]
                check(any(segment), 'Silent preview')
                dot = sum(x*y for x, y in zip(expected, segment))
                power = sum(x*x for x in expected)
                similarity = dot/math.sqrt(power*sum(y*y for y in segment))
                matches.append(dict(epoch=epoch, start_sample=i, gain=dot/power, cosine=similarity))
        check(len(matches) == len(events) and all(m['cosine'] > .999 for m in matches),
              'Missing or mismatched Ring 5 output')
        report['matches'] = matches
    (out/'evidence.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report), flush=True)


def run(args):
    out = args.output.resolve()
    fx = args.fixtures.resolve()
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('QEMU_WP2_')}
    options = dict(NOR=fx/'nor.bin', NAND=out/'nand.bin', INPUT=out/'input.txt',
                   FRAME=out/'frame.ppm', WFC_INDEX=fx/'wfc-index.txt',
                   STOCK_AUDIO=out/'bank.bin', PCM_STREAM=out/'speaker.pcm',
                   LIVE_FRAME=1, UNPLUGGED=1, HOST_RTC=1, STOCK_AWAKE=1, EXPLORATORY=0)
    env.update({'QEMU_WP2_'+k: str(v) for k, v in options.items()})
    argv = [str(args.qemu.resolve()), '-M', 'ats3089c-wp2', '-bios', str(fx/'compat.bin'),
            '-kernel', str(fx/'app.bin'), '-display', 'none', '-monitor', 'none',
            '-serial', 'file:uart.log', '-serial', 'null', '-serial', 'null', '-nic', 'none',
            '-icount', 'shift=3,align=off', '-no-reboot']
    deadline = time.monotonic() + args.seconds
    captures = {}
    sequence = iter(PREVIEW)
    next_event = None
    with (out/'qemu.log').open('wb') as log, subprocess.Popen(
            argv, cwd=out, env=env, stdout=log, stderr=log,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as vm:
        print(f'Virtual watch running in {out}', flush=True)
        try:
            last = None
            while time.monotonic() < deadline and not (out/'stop').exists():
                if vm.poll() is not None:
                    raise RuntimeError(f'Emulator exited with {vm.returncode}. See {out}/qemu.log')
                time.sleep(.012)
                if args.preview:
                    if next_event is None:
                        if (out/'uart.log').is_file() and 'launcher ui_enter clock view' in (out/'uart.log').read_text(errors='replace'):
                            next_event = time.monotonic() + 5
                    elif time.monotonic() >= next_event:
                        try:
                            screen = (out/'frame.ppm').read_bytes()
                        except OSError:
                            continue
                        event = next(sequence, None)
                        if event is None:
                            (out/'result.ppm').write_bytes(screen)
                            break
                        name, commands = event
                        (out/(name+'.ppm')).write_bytes(screen)
                        if name == 'sounds-row':
                            commands = touch(155, sounds_row(screen))
                        with (out/'input.txt').open('a', newline='\n') as stream:
                            stream.write(commands)
                        next_event = time.monotonic() + (4 if name == 'volume' else 2)
                try:
                    path = out/'speaker.pcm'
                    stamp = path.stat().st_mtime_ns
                    if stamp == last:
                        continue
                    data = path.read_bytes()
                    last = stamp
                except OSError:
                    continue
                if len(data) <= 12:
                    continue
                rate, end, epoch = struct.unpack_from('<III', data)
                # The watch initializes its DAC with silent 48 kHz buffers before the launcher.
                if rate == 48000 and not any(data[12:]) and next_event is None:
                    continue
                check(rate == 16000, 'Unexpected virtual speaker rate')
                start = end - (len(data)-12)//2
                track = captures.setdefault(epoch, bytearray())
                if start > len(track)//2:
                    raise ValueError('Virtual speaker capture dropped samples')
                track.extend(data[12 + len(track) - start*2:])
                (out/f'capture-{epoch}.wav').write_bytes(cmf_act.wav_bytes(track))
        finally:
            if vm.poll() is None:
                vm.terminate()
                vm.wait(timeout=10)
    if args.preview:
        measure(out, args.control, captures)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('image', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--stock', type=Path, default=Path('local') / jx402.STOCK_FILE)
    p.add_argument('--fixtures', type=Path, default=Path('local/emulator/fixtures'))
    p.add_argument('--qemu', type=Path, default=Path('local/emulator/runtime/cmf-emulator-windows-x64/qemu-system-arm.exe'))
    p.add_argument('--control', action='store_true')
    p.add_argument('--preview', action='store_true', help='Trigger the Ring 5 volume preview and check the virtual speaker')
    p.add_argument('--seconds', type=int, default=300)
    opts = p.parse_args()
    prepare(opts)
    run(opts)

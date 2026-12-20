"""JX402 ringtone files. This codec path is independent of the SDK speech decoder."""
from dataclasses import dataclass
import io
import math
import os
from pathlib import Path
import subprocess
import tempfile
import wave

MAGIC = b'\xb6\xf9'
RATE = 16_000
SAMPLES = 1024
FRAME_TIME = SAMPLES / RATE
MAX_SECONDS = 30


@dataclass(frozen=True)
class Stream:
    adts: bytes
    frames: int
    pad: bytes

    @property
    def seconds(self):
        return self.frames * FRAME_TIME


def _parse(data, padded):
    pos = count = 0
    while pos < len(data):
        if padded and count and len(data) - pos == 1:
            break  # the final word can contain one nonzero unused byte
        header = data[pos:pos + 7]
        # 12 sync bits, MPEG-4, no CRC, LC, frequency index 8, mono, 1 block.
        if (len(header) != 7 or header[:3] != b'\xff\xf1\x60'
                or header[3] & 0xfc != 0x40 or header[6] & 3):
            raise ValueError(f'Invalid mono 16 kHz AAC-LC header at byte {pos}.')
        size = ((header[3] & 3) << 11) | (header[4] << 3) | (header[5] >> 5)
        if size <= 7 or pos + size > len(data):
            raise ValueError(f'Truncated or empty AAC frame at byte {pos}.')
        pos += size
        count += 1
    if not count:
        raise ValueError('No AAC frames in this file.')
    return Stream(data[:pos], count, data[pos:])


def unpack(blob):
    if len(blob) % 2 or not blob.startswith(MAGIC):
        raise ValueError('Expected a complete Watch Pro 2 ACT file (B6 F9).')
    data = bytearray(len(blob) - 2)
    data[::2] = bytes(x ^ 0x08 for x in blob[3::2])
    data[1::2] = bytes(x ^ 0x14 for x in blob[2::2])
    return _parse(bytes(data), padded=True)


def pack(adts, pad=None):
    _parse(adts, padded=False)
    if pad is None:
        pad = bytes(len(adts) % 2)
    if len(pad) != len(adts) % 2:
        raise ValueError('Incorrect final word padding.')
    data = adts + pad
    out = bytearray(len(data))
    out[::2] = bytes(x ^ 0x14 for x in data[1::2])
    out[1::2] = bytes(x ^ 0x08 for x in data[::2])
    return MAGIC + bytes(out)


def _ffmpeg(args, data=None):
    # Exclude implicit searches in the working directory on Windows.
    dirs = [Path(p.strip('"')) for p in os.get_exec_path() if p]
    binary = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
    exe = next((str(p/binary) for p in dirs if p.is_absolute()
                and (p/binary).is_file() and os.access(p/binary, os.X_OK)), None)
    if not exe:
        raise ValueError('Install FFmpeg and add it to PATH, then restart the app.')
    cmd = [exe, '-nostdin', '-hide_banner', '-loglevel', 'error', '-xerror', *args]
    try:
        proc = subprocess.run(cmd, input=data, capture_output=True, timeout=45,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Audio conversion timed out.') from exc
    if proc.returncode or proc.stderr:
        raise ValueError('FFmpeg could not process this file. ' +
                         proc.stderr.decode(errors='replace').strip()[:220])
    return proc.stdout


def decode(blob, check_only=False):
    stream = unpack(blob)
    if stream.seconds > 300:
        raise ValueError('ACT file exceeds five minutes.')
    output = ['-f', 'null', '-'] if check_only else ['-f', 's16le', 'pipe:1']
    pcm = _ffmpeg(['-f', 'aac', '-i', 'pipe:0', *output], stream.adts)
    if not check_only and len(pcm) != stream.frames * SAMPLES * 2:
        raise ValueError('Unexpected number of decoded samples.')
    return pcm


def wav_bytes(pcm):
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return buf.getvalue()


def read_clip(path, start=0, seconds=MAX_SECONDS):
    if not math.isfinite(start) or start < 0 or not 0 < seconds <= MAX_SECONDS:
        raise ValueError('Check the start time and duration.')
    pcm = _ffmpeg(['-protocol_whitelist', 'file,pipe', '-ss', str(start),
                   '-i', str(Path(path).resolve()), '-t', str(seconds),
                   '-map', '0:a:0', '-ac', '1', '-ar', str(RATE), '-f', 's16le', 'pipe:1'])
    if not pcm:
        raise ValueError('No audio at that position. Try an earlier start time.')
    return pcm


def encode(pcm, capacity=None):
    """Choose the highest of these AAC rates that fits. Never truncate an ADTS frame."""
    if not pcm or len(pcm) % 2 or len(pcm) > MAX_SECONDS * RATE * 2:
        raise ValueError('Expected 1 sample to 30 seconds of mono 16-bit PCM.')
    for rate in (24, 22, 20, 18, 16, 14, 12):
        data = _ffmpeg(['-f', 's16le', '-ar', str(RATE), '-ac', '1', '-i', 'pipe:0',
                        '-c:a', 'aac', '-profile:a', 'aac_low', '-b:a', f'{rate}k',
                        '-f', 'adts', 'pipe:1'], pcm)
        blob = pack(data)
        if capacity is None or len(blob) <= capacity:
            decode(blob, check_only=True)
            return blob
    raise ValueError('Audio exceeds this slot. Shorten the clip or choose a larger slot.')


def save_new(path, data):
    """Only publish a complete, re-read file. Never replace an existing name."""
    path = Path(path)
    if path.exists() or path.is_symlink():
        raise FileExistsError(f'Choose a new filename. {path.name} already exists.')
    stream = tempfile.NamedTemporaryFile(dir=path.parent, prefix='.cmf-', suffix='.tmp',
                                         delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            if stream.write(data) != len(data):
                raise OSError('Incomplete export.')
            stream.flush()
            os.fsync(stream.fileno())
        if temp.read_bytes() != data:
            raise OSError('The saved file failed verification.')
        if os.name == 'nt':
            os.rename(temp, path)  # Windows rename fails if the destination exists.
            temp = None
        else:
            os.link(temp, path)  # Atomic no-replace on POSIX.
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

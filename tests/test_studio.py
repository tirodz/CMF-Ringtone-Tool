"""Codec, stock-image integration and offline editor tests. No watch access."""
from pathlib import Path
import random
import shutil
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'act_emu'))
import cmf_act as codec
import jx402
import fwmod

FFMPEG = pytest.mark.skipif(not shutil.which('ffmpeg'), reason='requires FFmpeg')
STOCK = ROOT / 'local' / jx402.STOCK_FILE
NEEDS_STOCK = pytest.mark.skipif(not STOCK.exists(), reason='local stock image unavailable')


def noise(samples):
    return random.Random(42).randbytes(samples * 2)


def test_pair_transform():
    # Synthetic nine-byte ADTS packet with an arbitrary nonzero alignment byte.
    adts = bytes.fromhex('fff16040013ffc1122')
    stored = bytes.fromhex('b6f9 e5f7 5468 2b09 05f4 bf2a')
    assert codec.pack(adts, b'\xab') == stored
    stream = codec.unpack(stored)
    assert stream.adts == adts and stream.pad == b'\xab' and stream.frames == 1


@pytest.mark.parametrize('bad', ['', 'b6f9', 'b6f900', 'e1d3' + '00'*20, 'b6f9e5f7546816101548'])
def test_bad_container(bad):
    with pytest.raises(ValueError):
        codec.unpack(bytes.fromhex(bad))


@pytest.mark.parametrize('adts', ['fff15040011ffc01', 'fff16080011ffc01', 'fff16040011ffd01',
                                  'fff16040001ffc01', 'fff16040011ffc0100'])
def test_bad_adts(adts):
    with pytest.raises(ValueError):
        codec.pack(bytes.fromhex(adts))


@FFMPEG
def test_codec(tmp_path):
    pcm = noise(4097)
    path = tmp_path / 'noise & spaces.wav'
    codec.save_new(path, codec.wav_bytes(pcm))
    assert codec.read_clip(path) == pcm
    with pytest.raises(FileExistsError):
        codec.save_new(path, b'')
    blob = codec.encode(pcm)
    decoded = codec.decode(blob)
    assert len(decoded) == codec.unpack(blob).frames * 2048
    assert any(decoded)
    with pytest.raises(ValueError, match='exceeds'):
        codec.encode(pcm, capacity=1)
    with pytest.raises(ValueError):
        codec.read_clip(path, start=30)


def test_unknown_source():
    with pytest.raises(ValueError, match='SHA-256'):
        jx402.Firmware(b'AOTA' + bytes(8192))


@pytest.fixture(scope='module')
def stock():
    return jx402.Firmware.open(STOCK)


@NEEDS_STOCK
@FFMPEG
def test_stock_audit(stock):
    report = stock.audit()
    assert len(report['sounds']) == 11 and report['resource_count'] == 17
    assert [stock.sounds[key].frames for key in jx402.SLOTS] == [81, 34, 38, 24, 6]
    assert stock.build('ring1.act', stock.sdfs.get('ring1.act')) == stock.aota.data


@NEEDS_STOCK
@FFMPEG
@pytest.mark.parametrize('slot', jx402.SLOTS)
def test_replacement(stock, slot, tmp_path):
    path = tmp_path / 'user.wav'
    path.write_bytes(codec.wav_bytes(noise(96000)))
    blob = stock.encode_clip(slot, path, start=0.1)
    out = stock.build(slot, blob)
    assert out != stock.aota.data
    new = fwmod.Aota(out)
    assert new.verify()
    assert out[new.payload_end:] == stock.aota.data[stock.aota.payload_end:]
    raw = fwmod.lzma_unpack(new.get('sdfs_k.bin'))
    fs = fwmod.Sdfs(raw)
    assert fs.get(slot) == blob
    assert codec.decode(fs.get(slot)) == codec.decode(blob)
    assert [e['off'] for e in fs.files] == [e['off'] for e in stock.sdfs.files]
    assert all(fs.get(e['name']) == e['data'] for e in stock.sdfs.files if e['name'] != slot)
    assert new.get('ota.xml') != stock.aota.get('ota.xml')


@NEEDS_STOCK
def test_refuses_overflow_and_non_ringtone(stock):
    with pytest.raises(ValueError, match='capacity'):
        stock.build('ring5.act', bytes(1164))
    with pytest.raises(ValueError, match='Only ringtone'):
        stock.build('alarm.act', b'')
    with pytest.raises(ValueError, match='duration'):
        stock.encode_clip('ring5.act', 'unused.wav', duration=1)


@NEEDS_STOCK
@FFMPEG
@pytest.mark.skipif(sys.platform != 'win32', reason='Windows GUI')
def test_editor(tmp_path, monkeypatch):
    import desktop
    window = desktop.tk.Tk()
    window.withdraw()
    errors = []
    monkeypatch.setattr(desktop.messagebox, 'showerror', lambda *a, **k: errors.append(a))
    app = desktop.Studio(window)

    def wait():
        until = time.monotonic() + 15
        while app.busy:
            assert time.monotonic() < until
            window.update()
            time.sleep(0.01)
        assert not errors

    try:
        wait()
        assert app.fw and app.name == 'ring1.act'
        source = tmp_path / 'noise.wav'
        source.write_bytes(codec.wav_bytes(noise(16000)))
        app.select(source)
        wait()
        assert app.blob and app.pcm
        for kind in ['wav', 'act', 'bin']:
            path = tmp_path / ('test.' + kind)
            monkeypatch.setattr(desktop.filedialog, 'asksaveasfilename', lambda **k: str(path))
            app.export(kind)
            wait()
            assert path.stat().st_size > 0
        app.start.set('0.1')
        assert not app.blob
        app.select(tmp_path / 'test.act')
        wait()
        assert codec.wav_bytes(app.pcm) == (tmp_path / 'test.wav').read_bytes()
        app.choose_slot(4)
        assert str(app.build['state']) == 'disabled'
        app.load_fw(tmp_path / 'missing.bin')
        until = time.monotonic() + 5
        while app.busy:
            assert time.monotonic() < until
            window.update()
        assert errors and not app.fw and not app.blob
        assert str(app.build['state']) == 'disabled'
    finally:
        app.close()

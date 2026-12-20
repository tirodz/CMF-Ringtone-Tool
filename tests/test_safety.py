"""Negative cases for offline export and the archived device entry points."""
from pathlib import Path
import struct
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'act_emu'))
import cmf_act
import fwmod
import jx402
from ble_ringtone import RingtoneManager, WriteAborted


def test_transport_refused_before_io():
    class Unexpected:
        def shell(self, *args):
            pytest.fail('A command was sent')
    with pytest.raises(WriteAborted, match='disabled'):
        RingtoneManager(Unexpected())


@pytest.mark.parametrize('script', ['act_emu/cmf_shell.py', 'act_emu/cmf_flash_plan.py',
                                    'tools/pair_and_probe.py', 'act_emu/build_custom_ring1.py'])
def test_obsolete_entry_points_refuse_before_import(script, tmp_path):
    proc = subprocess.run([sys.executable, '-IS', str(ROOT/script)], cwd=tmp_path,
                          capture_output=True, text=True, timeout=5)
    assert proc.returncode and 'disabled' in proc.stderr
    assert not list(tmp_path.iterdir())


def test_failed_save_does_not_publish_partial_image(tmp_path, monkeypatch):
    def fail(_):
        raise OSError('Simulated I/O failure')
    monkeypatch.setattr(cmf_act.os, 'fsync', fail)
    with pytest.raises(OSError):
        cmf_act.save_new(tmp_path/'offline.bin', b'payload')
    assert not list(tmp_path.iterdir())


def test_conflicting_destination_preserved(tmp_path, monkeypatch):
    dest = tmp_path/'existing.bin'
    def conflict(_):
        dest.write_bytes(b'original')
    monkeypatch.setattr(cmf_act.os, 'fsync', conflict)
    with pytest.raises(FileExistsError):
        cmf_act.save_new(dest, b'other')
    assert dest.read_bytes() == b'original'
    assert list(tmp_path.iterdir()) == [dest]


@pytest.mark.parametrize('mutate', ['short', 'huge', 'extra', 'broken'])
def test_malformed_compressed_resource(mutate):
    blob = bytearray(fwmod.lzma_pack(bytes(512)))
    if mutate == 'short':
        blob = blob[:12]
    if mutate == 'huge':
        struct.pack_into('<I', blob, 12, 0xffffffff)
    if mutate == 'extra':
        blob.extend(b'junk')
        struct.pack_into('<I', blob, 8, len(blob)-16)
    if mutate == 'broken':
        blob[20] ^= 1
    with pytest.raises(ValueError):
        fwmod.lzma_unpack(blob)


@pytest.mark.parametrize('duplicate', [True, False])
def test_ambiguous_directory_refused(duplicate):
    data = bytearray(2048)
    data[:4] = b'AOTA'
    struct.pack_into('<I', data, 12, 2)
    struct.pack_into('<I', data, 20, len(data))
    for i in range(2):
        pos = fwmod.DIR_OFF+i*32
        data[pos] = 65 if duplicate else 65+i
        struct.pack_into('<II', data, pos+16, 1024+(512*i if duplicate else 0), 30)
    with pytest.raises(ValueError, match='duplicate|Overlapping'):
        fwmod.Aota(data)


def test_wrong_firmware_fails_without_export(tmp_path):
    fake = tmp_path/'untrusted.bin'
    fake.write_bytes(bytes(1024))
    with pytest.raises(ValueError):
        jx402.Firmware.open(fake)
    assert list(tmp_path.iterdir()) == [fake]


def test_bad_image_never_replaces_a_verified_export(tmp_path, monkeypatch):
    dest = tmp_path/'image.bin'
    original = tmp_path/'stock.bin'
    original.write_bytes(b'unrecognized firmware')
    import studio
    monkeypatch.setattr(sys, 'argv', ['studio', 'build', str(original),
                                     'input.act', str(dest), '--slot', '1'])
    assert studio.main() == 1
    assert not dest.exists()
    assert original.read_bytes() == b'unrecognized firmware'

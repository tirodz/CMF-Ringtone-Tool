"""Offline, single-slot edits to the stock Watch Pro 2 1.0.0.73 update."""
import hashlib
from pathlib import Path
import re
import struct
from xml.etree import ElementTree as ET

import cmf_act
from fwmod import Aota, Sdfs, crc32, sum32_words, lzma_pack, lzma_unpack, HDR_SIZE, DIR_OFF, ALIGN

STOCK_FILE = 'JX402_V1.0.0.73.bin'
STOCK_HASH = '30903fc8ce6db4f8860bb554366635db3d2bcbb2d43827b3b50fbbac22b59353'
SLOTS = tuple(f'ring{i}.act' for i in range(1, 6))
RESOURCE = 'sdfs_k.bin'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def word(data, offset):
    return struct.unpack_from('<I', data, offset)[0]


def put(data, offset, value):
    struct.pack_into('<I', data, offset, value)


def _validate(a):
    """Verify both container CRCs, all directory entries, XML and the SDFS sums."""
    a.verify()
    root = ET.fromstring(a.get('ota.xml'))
    require(root.findtext('firmware_version/board_name') == 'jx402_01_3089c', 'Wrong board.')
    item = root.find("./partitions/partition[file_name='sdfs_k.bin']")
    require(item is not None, 'Missing system resource manifest.')
    blob = a.get(RESOURCE)
    raw = lzma_unpack(blob)
    for tag, expected in [('file_size', len(blob)), ('orig_size', len(raw)), ('checksum', crc32(raw))]:
        require(int(item.findtext(tag), 0) == expected, f'Invalid manifest {tag}.')
    s = Sdfs(raw)
    start = s.table_offset()
    require(raw.startswith(b'sdfs.bin') and s.part_size == len(raw) and len(s.files) == s.count,
            'Invalid resource directory.')
    require(sum32_words(raw[32:start]) == word(raw, 24), 'Incorrect directory checksum.')
    require(sum32_words(raw[start:]) == word(raw, 28), 'Incorrect resource checksum.')
    for entry in s.files:
        require(entry['off'] >= start and entry['off'] % 64 == 0 and
                len(entry['data']) == entry['size'] and
                sum32_words(entry['data']) == word(entry['raw'], 28),
                'Invalid resource ' + entry['name'])
        start = entry['off'] + entry['size']
    return s


def _manifest(xml, compressed, raw):
    # Preserve the vendor's formatting and all other partitions verbatim.
    mark = xml.index(b'<file_name>sdfs_k.bin</file_name>')
    end = xml.index(b'</partition>', mark)
    block = xml[mark:end]
    for tag, val in [(b'file_size', len(compressed)), (b'checksum', crc32(raw))]:
        pattern = b'<' + tag + b'>0x[0-9a-fA-F]+</' + tag + b'>'
        value = b'<' + tag + b'>' + hex(val).encode() + b'</' + tag + b'>'
        block, n = re.subn(pattern, value, block)
        require(n == 1, 'Unexpected resource metadata.')
    return xml[:mark] + block + xml[end:]


def _container(a, xml, compressed):
    # Only the last payload can change its allocation. Keep every earlier offset.
    last = a.entries[-1]
    require(last['name'] == RESOURCE and a.entries[0]['name'] == 'ota.xml', 'Unknown layout.')
    buf = bytearray(a.data[:last['off']])
    start, end = a.entries[0]['off'], a.entries[1]['off']
    require(len(xml) <= end - start, 'Manifest exceeds allocated space.')
    buf[start:end] = xml.ljust(end - start, b'\0')
    buf.extend(compressed)
    buf.extend(bytes(-len(buf) % ALIGN))
    for index, data in [(0, xml), (len(a.entries) - 1, compressed)]:
        entry = DIR_OFF + index * 32
        put(buf, entry + 20, len(data))
        put(buf, entry + 28, crc32(data))
    put(buf, 20, len(buf))
    put(buf, 24, crc32(memoryview(buf)[HDR_SIZE:]))
    put(buf, 4, crc32(buf[8:HDR_SIZE]))
    buf.extend(a.data[a.payload_end:])  # AGPS lives outside the AOTA CRC.
    return bytes(buf)


class Firmware:
    def __init__(self, data):
        require(hashlib.sha256(data).hexdigest() == STOCK_HASH,
                'Choose the unmodified JX402 1.0.0.73 update. SHA-256 does not match.')
        self.aota = Aota(data)
        self.sdfs = _validate(self.aota)
        self.sounds = {}
        for x in self.sdfs.files:
            if x['name'].endswith('.act'):
                stream = cmf_act.unpack(x['data'])
                require(cmf_act.pack(stream.adts, stream.pad) == x['data'], 'ACT round trip failed.')
                self.sounds[x['name']] = stream

    @classmethod
    def open(cls, path):
        require(Path(path).stat().st_size == 56903752, 'Unexpected file size for stock JX402 1.0.0.73.')
        return cls(Path(path).read_bytes())

    def audit(self):
        for name in self.sounds:
            cmf_act.decode(self.sdfs.get(name), check_only=True)
        return {
            'board': 'jx402_01_3089c', 'version': '1.0.0.73', 'sha256': STOCK_HASH,
            'entries': [e['name'] for e in self.aota.entries],
            'resource_count': self.sdfs.count,
            'agps_bytes': len(self.aota.data) - self.aota.payload_end,
            'sounds': {name: {'bytes': len(self.sdfs.get(name)), 'frames': stream.frames,
                              'seconds': stream.seconds, 'aac_check': 'passed',
                              'byte_round_trip': True} for name, stream in self.sounds.items()}
        }

    def encode_clip(self, name, path, start=0, duration=None):
        require(name in SLOTS, 'Choose Ring 1 through Ring 5.')
        # FFmpeg adds one AAC priming frame. Reserve it inside the original duration.
        limit = (self.sounds[name].frames - 1) * cmf_act.FRAME_TIME
        seconds = limit if duration is None else duration
        require(0 < seconds <= limit, f'Choose a duration up to {limit:.3f} seconds.')
        pcm = cmf_act.read_clip(path, start, seconds)
        return cmf_act.encode(pcm, len(self.sdfs.get(name)))

    def build(self, name, blob):
        require(name in SLOTS, 'Only ringtone slots may be changed.')
        size = len(self.sdfs.get(name))
        require(len(blob) <= size, 'ACT exceeds this slot’s byte capacity.')
        require(cmf_act.unpack(blob).frames <= self.sounds[name].frames,
                'ACT exceeds this slot’s original duration.')
        cmf_act.decode(blob)  # Also verify the exact number of decoded mono samples.
        raw = bytearray(self.sdfs.raw)
        index, entry = next((i, e) for i, e in enumerate(self.sdfs.files, 1) if e['name'] == name)
        offset = entry['off']
        raw[offset:offset + size] = blob.ljust(size, b'\0')
        put(raw, index * 32 + 16, len(blob))
        put(raw, index * 32 + 28, sum32_words(blob))
        start = self.sdfs.table_offset()
        put(raw, 24, sum32_words(raw[32:start]))
        put(raw, 28, sum32_words(raw[start:]))
        packed = lzma_pack(raw)
        xml = _manifest(self.aota.get('ota.xml'), packed, raw)
        out = _container(self.aota, xml, packed)
        rebuilt = Aota(out)
        checked = _validate(rebuilt)
        require([e['name'] for e in rebuilt.entries] == [e['name'] for e in self.aota.entries]
                and [e['off'] for e in rebuilt.entries] == [e['off'] for e in self.aota.entries],
                'Package layout changed.')
        require(rebuilt.get('ota.xml') == xml, 'Manifest read-back failed.')
        require([e['off'] for e in checked.files] == [e['off'] for e in self.sdfs.files],
                'Resource offsets changed.')
        require(checked.raw == raw and checked.get(name) == blob, 'ACT read-back failed.')
        for e in self.sdfs.files:
            if e['name'] != name:
                require(checked.get(e['name']) == e['data'], 'Unrelated resource changed.')
        for e in self.aota.entries[1:-1]:
            require(rebuilt.get(e['name']) == self.aota.get(e['name']), 'Unrelated partition changed.')
        require(out[rebuilt.payload_end:] == self.aota.data[self.aota.payload_end:], 'AGPS changed.')
        return out

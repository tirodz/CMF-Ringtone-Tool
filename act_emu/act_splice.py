#!/usr/bin/env python3
"""Concatenate full JX402 AAC streams or use the historical raw SDK speech path.

Usage:
  act_splice.py out.act seg1.act seg2.act ...   (segments are whole stock files)
  Watch files preserve the complete AAC frames, including encoder delay.
"""
import sys

XOR_KEY = bytes([0x57, 0x2a])
MAGIC = b'\xe1\xd3'
SILENCE_FRAME = bytes.fromhex('6e0f' * 10)


def deobfuscate(data: bytes) -> bytes:
    if data[:2] in (b'\xe1\xd3', b'\xe7\xa8'):
        return data
    return bytes(b ^ XOR_KEY[i % 2] for i, b in enumerate(data))


def obfuscate(data: bytes) -> bytes:
    return bytes(b ^ XOR_KEY[i % 2] for i, b in enumerate(data))


def full_frames(raw: bytes):
    """Return list of 20-byte frames (dropping magic and any short tail)."""
    body = raw[2:]
    n = len(body) // 20
    return [body[20*i:20*(i+1)] for i in range(n)]


def build(segments, pre_silence=0, gap_silence=0, tail_silence=0):
    # NOTE: pure "6e 0f" frames are NOT decoded as silence by a freshly opened
    # decoder - silence must come from donor files' natural quiet regions.
    # Best results: splice whole files (each begins with its own sync/init frame
    # b2 dd 03 42, so the decoder re-initializes at every splice point).
    out = bytearray(MAGIC)
    out += SILENCE_FRAME * pre_silence
    for seg in segments:
        out += b''.join(full_frames(seg))
        out += SILENCE_FRAME * gap_silence
    out += SILENCE_FRAME * tail_silence
    return bytes(out)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    dst = sys.argv[1]
    from pathlib import Path
    import cmf_act
    inputs = [Path(p).read_bytes() for p in sys.argv[2:]]
    if any(data.startswith(cmf_act.MAGIC) for data in inputs):
        stream = b''.join(cmf_act.unpack(data).adts for data in inputs)
        result = cmf_act.pack(stream)
        cmf_act.decode(result, check_only=True)
        cmf_act.save_new(dst, result)
        print(f'{dst}: {cmf_act.unpack(result).frames} AAC frames')
        return
    segments = [deobfuscate(data) for data in inputs]
    raw = build(segments)
    cmf_act.save_new(dst, obfuscate(raw))
    n = (len(raw) - 2) // 20
    print(f'{dst}: {len(raw)} bytes, {n} frames ({n*0.01:.2f}s @16kHz)')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f'Splice failed. {exc}')

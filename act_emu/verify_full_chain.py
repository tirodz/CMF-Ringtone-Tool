"""Reproduce a single-slot JX402 editor build offline, without playing audio."""
import argparse
from pathlib import Path
import sys

from jx402 import Firmware, SLOTS


def verify(stock, image, replacement, slot):
    fw = Firmware.open(stock)
    if slot not in SLOTS or replacement.stat().st_size > len(fw.sdfs.get(slot)):
        raise ValueError('Invalid slot or oversized replacement.')
    data = replacement.read_bytes()
    if data == fw.sdfs.get(slot):
        raise ValueError('Replacement is identical to the original.')
    expected = fw.build(slot, data)
    if image.stat().st_size != len(expected) or image.read_bytes() != expected:
        raise ValueError('Image differs from the verified single-slot rebuild.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('stock', 'image', 'replacement'):
        parser.add_argument(arg, type=Path)
    parser.add_argument('--slot', type=int, choices=range(1, 6), default=1)
    args = parser.parse_args()
    slot = SLOTS[args.slot-1]
    try:
        verify(args.stock, args.image, args.replacement, slot)
    except (ValueError, OSError) as exc:
        sys.exit(f'Offline check failed. {exc}')
    print(f'Exact offline rebuild for {slot}. Hardware compatibility is untested. Do not flash.')


if __name__ == '__main__':
    main()

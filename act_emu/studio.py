"""Command-line tools for offline Watch Pro 2 ringtone projects."""
import argparse
import json
from pathlib import Path
import sys

import cmf_act as codec
import jx402


def run(args):
    if args.action == 'decode':
        data = args.source.read_bytes()
        result = codec.wav_bytes(codec.decode(data))
    elif args.action == 'encode':
        result = codec.encode(codec.read_clip(args.source, args.start, args.duration))
    else:
        fw = jx402.Firmware.open(args.firmware)
        if args.action == 'inspect':
            print(json.dumps(fw.audit(), indent=2))
            return
        slot = f'ring{args.slot}.act'
        if args.source.suffix.lower() == '.act':
            if args.start or args.duration is not None:
                raise ValueError('Use start and duration only with unencoded audio.')
            if args.source.stat().st_size > len(fw.sdfs.get(slot)):
                raise ValueError('ACT exceeds this slot’s byte capacity.')
            blob = args.source.read_bytes()
        else:
            blob = fw.encode_clip(slot, args.source, args.start, args.duration)
        result = fw.build(slot, blob)
    codec.save_new(args.output, result)
    if args.action == 'build':
        print('Offline test image only. Physical installation is unverified. Do not flash.')
    print(f'Wrote {args.output} ({len(result):,} bytes).')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for name in ('inspect', 'encode', 'decode', 'build'):
        cmd = commands.add_parser(name)
        if name in ('inspect', 'build'):
            cmd.add_argument('firmware', type=Path)
        if name != 'inspect':
            cmd.add_argument('source', type=Path)
            cmd.add_argument('output', type=Path)
        if name in ('encode', 'build'):
            cmd.add_argument('--start', type=float, default=0, help='seconds')
            cmd.add_argument('--duration', type=float, default=30 if name == 'encode' else None,
                             help='seconds (build defaults to the slot limit)')
        if name == 'build':
            cmd.add_argument('--slot', type=int, choices=range(1, 6), default=1)
    try:
        run(parser.parse_args())
    except (ValueError, OSError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

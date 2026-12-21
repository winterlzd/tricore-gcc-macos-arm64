#!/usr/bin/env python3
"""Read TC264 PFlash twice. Keep unknown pages out of the sparse Intel HEX."""
from collections import Counter
from pathlib import Path
import argparse
import json
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASE = 0xa0000000
END = BASE + 0x280000


def decode(log):
    cursor = BASE
    ranges = []
    data = {}
    chip = None
    for line in log.read_text().splitlines():
        if line.startswith('CHIP '):
            chip = int(line.split()[1], 0)
        if not line.startswith(('DATA ', 'GAP ', 'BLANK ')):
            continue
        kind, raw, *values = line.split()
        addr = int(raw, 0)
        if addr != cursor:
            raise ValueError(f'Unexpected record at {addr:#x}, expected {cursor:#x}')
        details = {}
        if kind == 'DATA':
            block = b''.join(int(x, 0).to_bytes(4, 'little') for x in values)
            size = len(block)
            for offset in range(0, size, 32):
                data[addr + offset] = block[offset:offset + 32]
        elif kind == 'BLANK':
            size = int(values[0], 0)
        else:
            size = 32
            details = dict(fsr=values[0], ecc=values[1])
        if not size or size % 32 or addr + size > END:
            raise ValueError('Invalid block size')
        if not ranges or ranges[-1]['kind'] != kind or ranges[-1]['status'] != details:
            ranges.append(dict(start=hex(addr), kind=kind, size=0, status=details))
        ranges[-1]['size'] += size
        cursor += size
    if cursor != END or chip not in (0x05476852, 0x05466052) or BASE not in data:
        raise ValueError('Incomplete scan or missing boot page')
    return chip, ranges, data


def record(offset, kind, payload):
    body = bytes([len(payload)]) + offset.to_bytes(2, 'big') + bytes([kind]) + payload
    return ':' + body.hex().upper() + f'{-sum(body) & 255:02X}\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--logs', nargs=2, type=Path, help='Process two existing scan logs offline')
    args = parser.parse_args()
    out = Path(tempfile.mkdtemp(prefix='tc264-', dir=ROOT / 'build'))
    print(out, flush=True)
    logs = args.logs or [out / f'scan{i}.log' for i in (1, 2)]
    if not args.logs:
        for log in logs:
            with log.open('wb') as stream:
                subprocess.run([ROOT / 'tools/aurix/direct/bin/openocd', '-f', 'boards/tc264-pflash.cfg',
                                '-f', 'scripts/read-tc264.tcl'], cwd=ROOT, stdout=stream,
                               stderr=subprocess.STDOUT, check=True)
    chip, ranges, data = decode(logs[0])
    if (chip, ranges, data) != decode(logs[1]):
        raise ValueError('Scans differ. No verified output generated.')
    counts = Counter()
    for item in ranges:
        counts[item['kind']] += item['size']
    manifest = dict(chip=hex(chip), bytes=counts, ranges=ranges)
    (out / 'map.json').write_text(json.dumps(manifest, indent=2) + '\n')
    name = 'partial.hex' if counts['GAP'] else 'pflash.hex'
    with (out / name).open('w') as stream:
        upper = None
        for addr, page in data.items():
            if upper != addr >> 16:
                upper = addr >> 16
                stream.write(record(0, 4, upper.to_bytes(2, 'big')))
            stream.write(record(addr & 65535, 0, page))
        stream.write(record(0, 1, b''))
    print(name, dict(counts))
    if counts['GAP']:
        raise SystemExit('Partial backup only. See GAP records in map.json.')


if __name__ == '__main__':
    main()

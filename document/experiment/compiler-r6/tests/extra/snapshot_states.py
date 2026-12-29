"""Replay the snapshot fixtures with independent initial RAM and alias choices."""
import argparse
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / 'history/r5/tools'))
from rvstate import BASE, MASK, RW, WINDOW, execute

CASES = ('form', 'alias', 'left', 'right', 'nested', 'pointer', 'pointer-store',
         'store', 'sum', 'mixed', 'shared', 'width1', 'width2', 'width4')


def verify(folder, seed):
    rng = random.Random(seed)
    for name in CASES:
        image = (folder / f'snapshot-{name}.elf').read_bytes()
        width = int(name[-1]) if name.startswith('width') else 8
        for i in range(256):
            regs = [0] + [rng.getrandbits(64) for _ in range(31)]
            regs[8] = BASE
            memory = bytearray(rng.randbytes(WINDOW))

            def read(address, size=8):
                offset = address - RW
                return int.from_bytes(memory[offset:offset+size], 'little')

            def write(address, value):
                offset = address - RW
                memory[offset:offset+8] = value.to_bytes(8, 'little')

            # Reserve a second word for the sum. Force both window edges,
            # identical pointers and writes to an address used by a load.
            a, b = (RW + 8 * rng.randrange(WINDOW // 8 - 1) for _ in range(2))
            if i % 7 == 0:
                b = a
            if i < 3:
                a, b = [(RW, RW+WINDOW-8), (BASE+24, BASE+24), (BASE, BASE+24)][i]
            p, q = a, b
            if name in ('left', 'right'):
                p, q = a-8, b-8
            if name == 'nested':
                p, q = RW+32, RW+40
                write(p, a)
                write(q, b)
            regs[5:7] = p, q
            result = execute(image, regs, bytes(memory))

            # Compute expected contents directly before and after publication.
            old = read(a, width)
            extra = read(a+8) if name == 'sum' else 0
            if name == 'store':
                write(BASE+24, 55)
            if name == 'pointer-store':
                write(BASE, 55)
                old = read(a)
            now = read(b, width)
            if name == 'shared':
                extra = old
            if name == 'mixed':
                extra = now
            probes = [(old + extra) & MASK, now, 7, 9]
            if (result.status or result.regs[5] != q or result.regs[28:] != probes
                    or result.memory != memory):
                raise ValueError(name, seed, i, a, b, result.status, result.regs[28:], probes)
    print('PASS', len(CASES) * 256, 'snapshot states, seed', seed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='output of tools/snapshots.py or the novel suite')
    parser.add_argument('--seed', type=int, default=39)
    args = parser.parse_args()
    verify(args.folder, args.seed)

"""Count the stack used to demand the last packet after a long prefix."""
import argparse
from pathlib import Path

from alignment import program
from common import GUEST, RELEASE, ROOT, compile_file, digest, record, require, run


def verify(out, compiler=RELEASE, vm=GUEST, prior=None):
    out.mkdir(parents=True, exist_ok=True)
    module = prior or ROOT/'src/Target/Image/Relocation.vt'
    image = out/'Alignment.elf'
    build = compile_file(compiler, program(module), image, vm=vm)
    report = dict(module=digest(module), compiler=digest(compiler), image=build['elf'], samples={})
    # Keep n words in both forms. The second has a label before every
    # word and another at the end, for 2*n + 1 rows.
    for name, selector, pad, tagged in [('code', 254, 2, False), ('stream', 255, 3, True)]:
        rows = report['samples'][name] = {}
        for n in (0, 63, 64, 499, 500, 4095, 4096):
            data = bytearray()
            for i in range(n):
                if tagged:
                    data.extend((0, i % 256))
                data.extend((1, i % 256))
            if tagged:
                data.extend((0, n % 256))
            expected = bytes(data) + bytes([pad]) * (n % 2)
            _, stats = run(image, bytes([selector])+data, vm=vm, expect=expected)
            rows[n] = dict(words=n, labels=len(data)//2-n, output=digest(expected), **stats)
    record(out/'result.json', report)
    # Compare both parities. A pending reader alone would take 40 B per
    # word. Allow a fixed frame of slack independent of the prefix length.
    for name, rows in report['samples'].items():
        for short, long in [(63, 4095), (64, 4096)]:
            require(rows[long]['stack'] <= rows[short]['stack'] + 48,
                    'alignment stack grew with prefix', name, short, long)
    print('PASS 14 alignment workloads, odd and even, with and without labels')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--vm', type=Path, default=GUEST)
    parser.add_argument('--prior', type=Path, help='R4 Relocation.vt for the negative control')
    args = parser.parse_args()
    verify(args.out, args.compiler, args.vm, args.prior)

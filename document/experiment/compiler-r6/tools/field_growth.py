"""Move a field across otherwise identical rows, keeping the called method fixed."""
import argparse
from pathlib import Path

from common import GUEST, RELEASE, digest, record, require, run


def measure(out, compiler, vm):
    out.mkdir(parents=True, exist_ok=True)
    main = b'\nMain x => T { a => x } -> Show\n'
    valid = b'@T [a]\n    Show => a\n'
    duplicate = b'@T [a,a]\n    Show => a\n'
    image, _ = run(compiler, main+valid, vm=vm)
    method = out/'show.elf'
    method.write_bytes(image)
    run(method, b'xy', vm=vm, expect=b'xy')
    _, fault = run(compiler, main+duplicate, vm=vm, status=1, expect=b'')
    rows = {}
    # Rejection occurs during table checking. A successful build can mask
    # this depth behind the stack used by later stages for short inputs.
    for kind, template, lengths in [('duplicate', duplicate, (128, 512, 2048)),
                                    ('valid', valid, (1536, 2048))]:
        rows[kind] = {}
        for n in lengths:
            filler = b'Ignored x => x\n' * n
            rows[kind][n] = {}
            for where, body in [('early', template+filler), ('late', filler+template)]:
                _, stats = run(compiler, main+body, vm=vm, status=int(kind=='duplicate'),
                               expect=image if kind=='valid' else b'')
                if kind=='duplicate':
                    require(stats['marker']==fault['marker'], 'different duplicate failure', n, where)
                rows[kind][n][where] = stats
    return dict(compiler=digest(compiler), image=digest(image), rows=rows)


def verify(out, compiler=RELEASE, vm=GUEST):
    report = measure(out, compiler, vm)
    record(out/'result.json', report)
    for kind, rows in report['rows'].items():
        lo, hi = min(rows), max(rows)
        require(rows[hi]['late']['stack'] - rows[lo]['late']['stack'] < (hi-lo)*16,
                'one traversal frame per preceding row', kind, rows)
    print('PASS field positions, five pairs with valid and duplicate fields')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--vm', type=Path, default=GUEST)
    args = parser.parse_args()
    verify(args.out, args.compiler, args.vm)

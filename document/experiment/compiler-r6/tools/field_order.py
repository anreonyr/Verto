"""Observe field paths in the same order as the complete declaration tables."""
import argparse
from itertools import product
from pathlib import Path
import subprocess

from common import FLAGS, GUEST, RELEASE, ROOT, digest, record, require, run
from completion import packet
from legacy import internal_path
from meter import qword


FIELD = '@T [a]\n'
BODIES = {
    'field': '',
    'rule': 'Unused _ => Apple\n',
    'method': '    Foo => Apple\n',
    'missing-method': 'Unused x => x -> Foo\n',
    'dollar': 'Unused x => $\n',
    'empty-body': 'Unused x =>\n',
    'duplicate-field': '@U [b,b]\n',
    'duplicate-name': 'Other _ => !Pear\nSome !Pear => ~\n',
}
ROOTS = {'pear': 'Main x => Pear\n', 'identity': 'Main x => x\n'}


def verify(out, compiler=RELEASE, vm=GUEST):
    out.mkdir(parents=True, exist_ok=True)
    probe = out/'marker-path'
    subprocess.run(['gcc', *FLAGS, '-DMARKER_PATH', ROOT/'tools/Guest.c', '-o', probe], check=True)
    image = compiler.read_bytes()
    pool, heap = qword(image, 216), qword(image, 184)
    report = dict(compiler=digest(image), controls={}, cases={}, differences=[])

    def reject(group, name, raw, expected=None):
        _, stats = run(compiler, raw, vm=vm, status=1, expect=b'')
        path = internal_path(probe, compiler, raw, stats)
        report[group][name] = dict(source=digest(raw), path=path, expected=expected)
        if expected is not None and path[-1] != expected:
            report['differences'].append(name)
        return path[-1]

    # C! fails on a continuation, A/1 on the initial of a later component.
    # Calibrate both with no competing error. A marker byte alone can alias
    # an ordinary character, an internal identity, or bits of a heap pointer.
    owners = {o: reject('controls', o, packet(o, FIELD)) for o in ('C!', 'A/1')}
    require(len(set(owners.values())) == 2 and
            all(pool+65536 <= p < heap and (p-pool) % 256 == 0 for p in owners.values()),
            'expected distinct internal path diagnostics', owners)
    pear = pool + 256*ord('P')
    reject('controls', 'pear', packet('C', FIELD, ROOTS['pear']), pear)

    # Shapes are built before their fields are opened, most recent first.
    # A malformed first field must fail before it has any position to read.
    # A successful first field must observe its path before its own tail.
    for owner, address in owners.items():
        reject('controls', owner+'-shape', packet(owner, FIELD+'@T [b]\n'), pool + 256*ord('T'))
        reject('controls', owner+'-empty', packet(owner, FIELD+'@U []\n'), 0)
        reject('controls', owner+'-tail', packet(owner, '@T [a,a]\n'), address)

    for reverse, owner, body, root in product((False, True), owners, BODIES, ROOTS):
        name = '/'.join(('other-first' if reverse else 'root-first', owner, body, root))
        raw = packet(owner, FIELD+BODIES[body], ROOTS[root], reverse)
        expected = pear if not reverse and root == 'pear' else owners[owner]
        reject('cases', name, raw, expected)

    record(out/'result.json', report)
    require(not report['differences'], 'field observation order', report['differences'])
    print('PASS', len(report['cases']), 'project cases and', len(report['controls']), 'controls')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--vm', type=Path, default=GUEST)
    args = parser.parse_args()
    verify(args.out, args.compiler, args.vm)

"""Compare the failure selected by two r6 compilers, including simultaneous errors."""
import argparse
import csv
from functools import cache
from itertools import permutations
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from common import ROOT, FLAGS, RELEASE, digest, record, require
from declarations import SINGLE, HEAP, source
from meter import directory, neutral_env, qword

FRAGMENTS = [
    SINGLE['apple'][0], SINGLE['pear'][0], 'Broken _ => ?Missing',
    'Ghost _ => [!Berry,!Berry]', 'Last _ => []', SINGLE['unknown-method'][0],
    SINGLE['no-receiver'][0], 'Stray _ => [', 'Bad _ => [a : ~]',
    'Help x => x\n    x => x', SINGLE['missing-subject'][0], 'Gone _ => NotThere',
    'Empty _ => !Seed', 'Future !Seed => [!Seed, ?Seed]', 'Nest _ => Inner !Pear',
    'Inner !Pear => !Safer', 'Kin !Saw => Inner Inner !Saw',
    'Pair x => x\n    !Gem => !Gem', 'Shell _ => [Inner !Pear, Inner !Pear, !Apple, !Apple]',
]


def failure_tree(events, root, tags, empty, pool, heap):
    # Read committed slots, never evaluate a suspension. The trace records
    # each complete payload before the slot can be observed by another rule.
    slots = {}
    with events.open() as f:
        for row in csv.reader(f):
            if row[1] in ('construct', 'published'):
                slots[int(row[2])] = tuple(map(int, row[5:]))
            elif row[1] == 'release':
                del slots[int(row[2])]

    @cache
    def tree(p):
        if p == empty:
            return None
        if pool <= p < heap:
            index, offset = divmod(p - pool, 256)
            require(offset in (0, 32), 'unknown literal', p)
            return index if not offset else [index, None]
        kind, head, tail = slots[p]
        if kind == tags['Nil']:
            return None
        if kind == tags['Pair']:
            return [tree(head), tree(tail)]
        if kind == tags['Atom']:
            return tree(head)
        require(kind == tags['Delay'], 'unknown node', kind)
        return ['Delay', tree(head)]  # code addresses differ between images

    return tree(root)


def reader(folder, compiler):
    image = compiler.read_bytes()
    tags = directory(image)['tags']
    empty, pool, heap = (qword(image, off) for off in (208, 216, 184))
    events = folder / 'slots.csv'
    env = dict(neutral_env(), VERTO_AUDIT=str(events))

    def observe(data):
        p = subprocess.run([folder / 'observer', compiler], input=data,
                           env=env, capture_output=True, timeout=120)
        require(p.returncode in (0, 1), 'guest trap', p.stderr[:256])
        if not p.returncode:
            require(p.stdout.startswith(b'\x7fELF'), 'no image')
            return p.stdout, None, None, None
        path, stats = map(json.loads, p.stderr.splitlines())
        require(not p.stdout and stats['status'] == 1, 'partial output')
        shape = failure_tree(events, path[0], tags, empty, pool, heap)
        # The legacy marker is only a byte from the last address. A
        # different slot may have the same value, or a different marker.
        end = path[-1]
        require((end >> 8) & 255 == stats['marker'], 'marker extraction')
        slot = end if heap <= end < heap + stats['heap'] and (end-heap) % 32 == 0 else None
        return b'', shape, stats['marker'], slot

    return observe


def compare(reference, compiler, out):
    cases = {f'{i}-{j}': source('Main x => x\n' + FRAGMENTS[i] + '\n' + FRAGMENTS[j])
             for i, j in permutations(range(len(FRAGMENTS)), 2)}
    cases.update({k: source(s) for k, s in HEAP.items()})
    compare_cases(reference, compiler, out, cases)


def compare_cases(reference, compiler, out, cases):
    results = []
    mismatches = []
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subprocess.run(['gcc', *FLAGS, '-DOBSERVER', '-DMARKER_PATH', ROOT / 'tools/Guest.c',
                        '-o', folder / 'observer'], check=True)
        before, after = (reader(folder, path) for path in (reference, compiler))
        for name, data in cases.items():
            a, b = before(data), after(data)
            moved = a[2] != b[2]
            if a[:2] != b[:2] or (moved and (a[3] is None or b[3] is None)):
                mismatches.append(name)
            results.append(dict(case=name, input=digest(data), accepted=bool(a[0]),
                                outcome=digest(a[0] or json.dumps(a[1]).encode()),
                                markers=[a[2], b[2]]))
            if moved:
                results[-1]['marker_slots'] = [a[3], b[3]]
    count = sum(row['accepted'] for row in results)
    record(out, dict(before=digest(reference), after=digest(compiler), cases=len(results),
                     accepted=count, rejected=len(results)-count, differences=mismatches,
                     results=results))
    require(not mismatches, 'output, failure argument or non-heap marker differs', mismatches)
    print('PASS', count, 'identical images and', len(results)-count, 'identical failure arguments')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path, help='previous r6 compiler ELF')
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    args = parser.parse_args()
    compare(args.reference, args.compiler, args.out)

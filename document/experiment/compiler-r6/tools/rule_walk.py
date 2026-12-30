"""Isolate the production grouping rules, replacing only their reachability consumer."""
import argparse
from pathlib import Path

from common import GUEST, RELEASE, ROOT, compile_file, digest, record, require, run
from meter import directory, hits, instructions, load_csv, observe, qword
from trajectory import accesses

# The payload of each rule remains arbitrary. Checked always supplies a
# PairTerm / AtomTerm header. Each Fault has a distinct observable octet.
CASES = [
    ('empty', 'Run ~', None),
    ('empty-fields', 'Two [~, ~]', b'Y'),
    ('unused', 'Two [~, Fault [~, [66]]]', 66),
    ('first-a', 'Two [Fault [~, [65]], Fault [~, [66]]]', 65),
    ('first-b', 'Two [Fault [~, [66]], Fault [~, [65]]]', 66),
    ('pattern-a', 'Run [Row [65, Fault [~, [65]], Fault [~, [66]]]]', 65),
    ('pattern-b', 'Run [Row [65, Fault [~, [66]], Fault [~, [65]]]]', 66),
    ('pair-a', 'Run [Row [65, ~, [Fault [~, [65]] : Fault [~, [66]]]]]', 65),
    ('pair-b', 'Run [Row [65, ~, [Fault [~, [66]] : Fault [~, [65]]]]]', 66),
    ('spine-a', 'Run [Row [65, ~, Fault [~, [65]]] : Fault [~, [66]]]', 65),
    ('spine-b', 'Run [Row [65, ~, Fault [~, [66]]] : Fault [~, [65]]]', 66),
    ('spine-only', 'Run [Row [65, ~, ~] : Fault [~, [66]]]', 66),
    ('same-name', 'Run [Row [65, ~, ~], Row [65, ~, Fault [~, [65]]]]', 65),
    ('missing-entry', 'Run [Row [66, ~, ~]]', b'N'),
    ('interleaved', 'Run [Row [65, ~, ~], Row [66, ~, Fault [~, [66]]], Row [65, ~, Fault [~, [65]]]]', 66),
]

FIXTURE = b"""
Enter [[[_ : _]], _, _, _, _, _, _] => [89]
Enter [~, _, _, _, _, _, _] => [78]
Fault [_, [0]] => ~
Run rows => LowerRules [[65], rows]
Row [k, p, q] => [[PairTerm, [AtomTerm, [k]], p], q]
Two [p, q] => Run [Row [65, ~, p], Row [66, ~, q]]
Shared xs => [88, 89 : xs]
Build
    [~, _, back] => back
    [[_ : more], tree, back] => Build [more, tree, [Row [65, tree, tree] : back]]
Main [255 : xs] => Run Build [xs, Shared [65, 66, 67], ~]
"""


def program(loop):
    source = loop.read_bytes()
    anchor = b'\nGroupRows\n'
    require(source.count(anchor) == 1, 'unexpected grouping entry')
    tree = (ROOT/'src/Structure/Tree.vt').read_bytes()
    return (b'PairTerm AtomTerm Yes No ' + tree + (ROOT/'src/Structure/Name.vt').read_bytes()
            + source[source.index(anchor):] + FIXTURE
            + ''.join(f'Main [{i}] => {body}\n' for i, (_, body, _) in enumerate(CASES)).encode('ascii'))


def proof(elf, folder, stats):
    image = elf.read_bytes()
    info = directory(image)
    events = load_csv(folder/'events.csv')
    # Three rules with the same lazy field in both pattern and body.
    matches = [e for e in events if e['event'] == 'published' and e['kind'] == info['tags']['Pair']
               and e['head'] == qword(image, 216) + 88*256]
    require(len(matches) == 1 and not stats['collections'], 'missing shared pair or reused address')
    slot = matches[0]['slot']
    life = [e['event'] for e in events if e['slot'] == slot]
    require(life.count('force') == life.count('published') == 1, 'recomputed field', life)
    # NodeProof occupies the high word of the tag. Inspect decoded stores
    # and loads in the traversal, excluding ordinary pattern accesses.
    start, end = (info['pc'][name] for name in ('WalkTree', 'CompareValues'))
    ops = [x for x in accesses(image, instructions(folder))
           if slot <= x['address'] < slot+32 and start <= x['pc'] < end]
    fields = [x for x in ops if x['address'] != slot]
    require([x['address']-slot for x in fields] == [info['head'], info['tail']],
            'children revisited or read out of order', fields)
    issued = [x for x in ops if x['access'] == 'store']
    reused = [x for x in ops if x['access'] == 'load' and x['value'] >> 32]
    require(len(issued) == 1 and len(reused) == 5 and
            fields[-1]['step'] < issued[0]['step'] < reused[0]['step'] and
            all(x['value'] == issued[0]['value'] for x in reused), 'invalid completion proof', ops)
    return dict(slot=slot, generation=matches[0]['generation'], events=life,
                children=[x['step'] for x in fields], proof=issued[0]['step'],
                reused=[x['step'] for x in reused], walks=hits(stats,'WalkTree'))


def verify(out, compiler=RELEASE, vm=GUEST, instruments=ROOT/'build', prior=None):
    out.mkdir(parents=True, exist_ok=True)
    loop = prior or ROOT/'src/Compilation/Loop.vt'
    src, elf = out/'Walk.vt', out/'Walk.elf'
    src.write_bytes(program(loop))
    report = dict(loop=digest(loop), build=compile_file(compiler, src, elf, vm=vm), cases={})
    for i, (name, _, expected) in enumerate(CASES):
        ok = isinstance(expected, bytes)
        _, st = run(elf, bytes([i]), vm=vm, status=int(not ok), expect=expected if ok else b'')
        if isinstance(expected, int):
            require(st['marker'] == expected, name, st)
        report['cases'][name] = st
    samples = report['shared'] = {}
    for n in (3, 32, 128, 512):
        folder = out/f'shared-{n}'
        _, st = observe(elf, b'\xff'+b'q'*n, folder, vm=vm, instruments=instruments,
                        expected=b'Y', audit=n == 3, trace=n == 3)
        if n == 3:
            report['witness'] = proof(elf, folder, st)
        samples[n] = dict(steps=st['steps'], allocated=st['allocated'], stack=st['stack'],
                          published=st['published'], walks=hits(st, 'WalkTree'))
    if not prior:
        require(all(row['walks'] == n for n, row in samples.items()), 'expected one walk per rule', samples)
        require(samples[512]['stack'] - samples[32]['stack'] < 16*(512-32),
                'one traversal frame per rule', samples)
    record(out/'result.json', report)
    print('PASS', len(CASES), 'grouping cases, six shared references, four lengths')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--vm', type=Path, default=GUEST)
    parser.add_argument('--instruments', type=Path, default=ROOT/'build')
    parser.add_argument('--prior', type=Path)
    args = parser.parse_args()
    verify(args.out, args.compiler, args.vm, args.instruments, args.prior)

"""Isolate packet advancement from operand encoding and label lookup."""
import argparse
from pathlib import Path

from common import GUEST, RELEASE, ROOT, compile_file, digest, record, require, run
from cursors import fixture, octets


# Each suffix of the input in Edges and Mixed is a distinct label. Read
# the saved locations directly, bypassing the name table. Jal uses the
# first word, Recur the second. Measure returns rows in reverse order.
WORK = """
Words
    ~ => ~
    [_ : more] => [Word, Word : Words more]
Blocks
    ~ => ~
    [_ : more] => [[Data, Eight ~] : Blocks more]
EmptyBlocks
    ~ => ~
    [_ : more] => [[Data, ~] : EmptyBlocks more]
Edges
    ~ => ~
    xs :: [_ : more] => [Label xs, Jal [1, Label xs], Word : Edges more]
Mixed
    ~ => ~
    xs :: [_ : more] => [[Data, Eight ~], Label xs, Jal [1, Label xs], Word : Mixed more]
Destinations [pc, _, rows] => Append [FileSize [pc], SavedWords rows]
SavedWords
    ~ => ~
    [[?Data, _] : more] => SavedWords more
    [[?RelativeEdge, ?Jal, 1, [., . : _], _], ?Word : more] => [0 : SavedWords more]
    [[?RelativeEdge, ?Jal, 1, [., * : _], _], ?Word : more] => [1 : SavedWords more]
    [[?Recur, _, [*, . : _]] : more] => [0 : SavedWords more]
    [[?Recur, _, [*, * : _]] : more] => [1 : SavedWords more]
Loops
    ~ => ~
    [_ : more] => [Recur [65] : Loops more]
Literals
    ~ => ~
    [_ : more] => [[TestWord, [49]] : Literals more]
Main [1 : xs] => Finish PlaceRows [Words xs, Origin ~]
Main [2 : xs] => Finish PlaceRows [Blocks xs, Origin ~]
Main [3 : xs] => Finish PlaceRows [[[Data, xs]], Origin ~]
Main [4 : xs] => Destinations PlaceRows [Edges xs, Origin ~]
Main [5 : xs] => Finish Pack [Loops xs, Origin ~]
Main [6 : xs] => Finish Pack [Literals xs, Origin ~]
Main [7 : xs] => Finish PlaceRows [EmptyBlocks xs, Origin ~]
Main [8 : xs] => Destinations PlaceRows [Mixed xs, Origin ~]
Main [9 : xs] => Destinations Pack [Loops xs, Origin ~]
"""
NAMES = ('words', 'blocks', 'raw', 'edges', 'recur', 'literal', 'empty', 'mixed', 'recur-read')


def verify(out, compiler=RELEASE, vm=GUEST, prior=None):
    out.mkdir(parents=True, exist_ok=True)
    folder = prior or ROOT/'src/Target/Image'
    src, elf = out/'Growth.vt', out/'Growth.elf'
    src.write_text(fixture(folder) + WORK, encoding='ascii')
    build = compile_file(compiler, src, elf, vm=vm)
    del build['seconds']
    report = dict(build=build, samples={})
    for selector, name in enumerate(NAMES, 1):
        rows = report['samples'][name] = {}
        dense = name in ('edges', 'mixed', 'recur-read')
        lengths = (64, 128, 256, 512) if dense else (32, 256, 1024, 8193)
        for n in lengths:
            packets = n * {'empty': 0, 'literal': 2, 'mixed': 2}.get(name, 1)
            data = bytes([selector]) + bytes(n * (8 if name == 'raw' else 1))
            expected = octets(packets * 8)
            if name == 'edges':
                expected += bytes(i % 2 for i in range(n))
            elif name == 'mixed':
                expected += bytes([1]) * n
            elif name == 'recur-read':
                expected += bytes(i % 2 for i in reversed(range(n)))
            result, stats = run(elf, data, vm=vm, expect=expected)
            rows[n] = dict(packets=packets, output=digest(result), **stats)
    record(out/'result.json', report)
    if not prior:
        for name, rows in report['samples'].items():
            lo, hi = rows[min(rows)], rows[max(rows)]
            # Allow three extra five-word readers across both carries.
            # R5 added one for every packet or even an empty Data row.
            require(max(r['stack'] for r in rows.values()) <= lo['stack'] + 3 * 40,
                    'suspended cursor per input', name, lo, hi)
    print('PASS', sum(map(len, report['samples'].values())), 'cursor workloads across', len(NAMES), 'families')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--vm', type=Path, default=GUEST)
    parser.add_argument('--prior', type=Path, help='folder holding R5 rules for the baseline without a stack bound')
    args = parser.parse_args()
    verify(args.out, args.compiler, args.vm, args.prior)

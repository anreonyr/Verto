"""Distinguish eager address reads from a chain of deferred empty Data rows."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from common import FLAGS, GUEST, ROOT, RELEASE, compile_file, digest, record, require, run
from cursor_growth import NAMES, WORK
from cursors import cases, fixture, octets
from legacy import internal_path
from meter import qword

# One decision per edit. Count changed successes, changed first faults
# and whether the empty Data workload exceeds its stack bound.
EDITS = [
    ('past-end', '=> RepeatPC NextPC [pc]', '=> Addresses NextPC [pc]', (5, 7, False)),
    ('eager-recur', '[[[?Recur, key] : rest], [pc : more]',
     '[[[?Recur, key] : rest], [pc :: [_ : _] : more]', (4, 7, False)),
    ('eager-offset', '=> [SkipPackets [count, points] : OffsetPC [count, more]]',
     '=> SkipPackets [count, points]\n        pc :: [_ : _] => [pc : OffsetPC [count, more]]', (4, 17, False)),
    ('join-empty', '[~, prior] => [~ : prior]', '[~, prior] => prior', (0, 0, True)),
]


def observe(source, tests, folder, probe, compiler, vm):
    elf = folder/'Mutant.elf'
    build = compile_file(compiler, source.encode('ascii'), elf, vm=vm)
    image = elf.read_bytes()
    pool, nil = qword(image, 216), qword(image, 208)
    observed, paths, stack = {}, {}, {}
    for i, (name, _, _) in enumerate(tests):
        data = bytes([0, i])
        got, stats = run(elf, data, vm=vm, status=None)
        if stats['status']:
            path = internal_path(probe, elf, data, stats)
            fault = stats['marker']
            if fault == 0:
                require(path[1:] == [nil, 0, 0, 0], name, path)
            else:
                require(fault in (65, 66) and path[-1] == pool + fault*256, name, path)
            paths[name] = path
            observed[name] = fault
        else:
            observed[name] = got.hex()
    for n in (32, 256, 1024, 8193):
        data = bytes([NAMES.index('empty') + 1]) + bytes(n)
        _, stats = run(elf, data, vm=vm, expect=octets(0))
        stack[n] = stats['stack']
    exceeded = max(stack.values()) > stack[32] + 3*40
    return dict(source=build['source'], image=build['elf'], paths=paths,
                empty_stack=stack, exceeded=exceeded), observed


def compare(out, compiler, vm):
    tests = list(cases())
    # Reserve selector zero for the observations. WORK starts at one.
    arms = ''.join(f'Main [0, {i}] => {expr}\n' for i, (_, expr, _) in enumerate(tests))
    source = fixture(ROOT/'src/Target/Image') + WORK + arms
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        probe = folder/'marker-path'
        subprocess.run(['gcc', *FLAGS, '-DMARKER_PATH', ROOT/'tools/Guest.c', '-o', probe], check=True)
        base, original = observe(source, tests, folder, probe, compiler, vm)
        require(original == {k: (v.hex() if isinstance(v, bytes) else v) for k, _, v in tests},
                'original observations changed')
        require(not base['exceeded'], 'original empty Data stack', base['empty_stack'])
        base.update(observations=original)
        report = dict(compiler=digest(compiler), original=base, edits={})
        for key, old, new, expected in EDITS:
            require(source.count(old) == 1, key, 'edit site changed')
            item, now = observe(source.replace(old, new), tests, folder, probe, compiler, vm)
            accepted = {k: now[k] for k, v in original.items() if isinstance(v, str) and v != now[k]}
            rejected = {k: now[k] for k, v in original.items() if isinstance(v, int) and v != now[k]}
            stack = item['empty_stack']
            counts = len(accepted), len(rejected), item['exceeded']
            require(counts == expected, key, counts, accepted, rejected, stack)
            if item['exceeded']:
                require(all(s - stack[32] == 40*(n - 32) for n, s in stack.items()), key, stack)
            item.update(output_changes=accepted, first_fault_changes=rejected)
            report['edits'][key] = item
            print('PASS', key, *counts, stack[8193])
    record(out, report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--vm', type=Path, default=GUEST)
    args = parser.parse_args()
    compare(args.out, args.compiler, args.vm)

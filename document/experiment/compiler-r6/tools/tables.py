#!/usr/bin/env python3
"""Compile the actual name-table rules with a byte-selected v2 caller."""
import argparse
import json
from pathlib import Path
import random
import subprocess
from common import FLAGS, GUEST, ROOT, RELEASE, compile_file, digest, record, require, run

# Bytes are complete outputs. Integers select an octet on the failure path.
# Duplicates use the first octet of the repeated label.
CASES = [
    ('unused-table', 'Ignore Indexed Insert [Fault [~, [65]], Fault [~, [66]], Fault [~, [67]]]', b'Y'),
    ('empty-table', 'Read Lookup [Fault [~, [65]], Indexed ~]', b'-'),
    ('present-empty', 'Read Lookup [[65], Indexed Insert [[65], ~, ~]]', b'0'),
    ('missing-suffix', 'Read Lookup [[65,66], Indexed Insert [[65], 88, ~]]', b'-'),
    ('prefix-short', 'Read Lookup [[65], Indexed Both ~]', b'X'),
    ('prefix-long', 'Read Lookup [[65,66], Indexed Both ~]', b'Y'),
    ('unused-duplicate', 'Ignore Indexed Duplicate ~', b'Y'),
    ('duplicate-header', 'BucketHead Indexed Duplicate ~', b'A'),
    ('duplicate-before-hit', 'Read Lookup [[66], Indexed Insert [[66], 89, Duplicate ~]]', b'Y'),
    ('duplicate-after-hit', 'Read Lookup [[66], Indexed Insert [[65], 90, Topped ~]]', b'Y'),
    ('duplicate-requested', 'Read Lookup [[65], Indexed Duplicate ~]', 65),
    ('duplicate-in-bucket', 'Read Lookup [[65,66], Indexed Insert [[65], 90, Both ~]]', 65),
    ('shadow', 'Read Lookup [[65], BindKey [[[65], 90], Indexed Both ~]]', b'Z'),
    ('shadow-old-unused', 'Read Lookup [[65], BindKey [[[65], 90], Indexed Insert [[65], Fault [~, [65]], ~]]]', b'Z'),
    ('shadow-neighbor', 'Read Lookup [[65,66], BindKey [[[65], 90], Indexed Both ~]]', b'Y'),
    ('skip-bucket', 'Read Lookup [[66], [[65, Fault [~, [65]]], [66, [[[66], 89]]]]]', b'Y'),
    ('skip-key-tail', 'Read Lookup [[66 : Fault [~, [66]]], [[65, Fault [~, [65]]]]]', b'-'),
    ('skip-value', 'Present Lookup [[65], Indexed Insert [[65], Fault [~, [65]], ~]]', b'Y'),
    ('skip-neighbor', 'Read Lookup [[65], Indexed Insert [[65,66], Fault [~, [65]], Insert [[65], 88, ~]]]', b'X'),
    ('seek-skips', 'BucketHead BindKey [[[66], Fault [~, [66]]], [[65, Fault [~, [65]]]]]', b'A'),
    ('seek-first', 'Read Lookup [[65], BindKey [[[65], 90], [[65, Fault [~, [65]]] : Fault [~, [66]]]]]', b'Z'),
    ('skip-rest', 'Read Lookup [[65], [[65, [[[65], 88]]] : Fault [~, [66]]]]', b'X'),
    ('empty-key', 'Read Lookup [~, Indexed Insert [~, 88, ~]]', b'X'),
    ('alternate-key', 'Read Lookup [[255,65], Indexed Insert [[255,65], 90, Both ~]]', b'Z'),
    ('alternate-distinct', 'Read Lookup [[65], Indexed Insert [[255,65], 90, Both ~]]', b'X'),
    ('local-key', 'Read Lookup [[253,1,0,65], Indexed Insert [[253,1,0,65], 90, Both ~]]', b'Z'),
    ('fault-a', 'Fault [~, [65]]', 65),
    ('fault-b', 'Fault [~, [66]]', 66),
    ('force-value', 'Read Lookup [[65], Indexed Insert [[65], Fault [~, [65]], ~]]', 65),
    ('table-before-key', 'Read Lookup [Fault [~, [65]], Fault [~, [66]]]', 66),
    ('key-before-value', 'Read Lookup [Fault [~, [65]], [[65, Fault [~, [66]]]]]', 65),
    ('bucket-before-rest', 'Read Lookup [[65], [[65, Fault [~, [65]]] : Fault [~, [66]]]]', 65),
    ('full-key-order', 'Read Lookup [[65 : Fault [~, [65]]], [[65, [[[65 : Fault [~, [66]]], 89]]]]]', 65),
    ('insert-check-before-value', 'Read Lookup [[65], Indexed Insert [[65], Fault [~, [65]], Insert [[65 : Fault [~, [66]]], 89, ~]]]', 66),
    ('initial-old-a', 'Read Lookup [[65], Indexed Insert [Fault [~, [66]], 89, Insert [Fault [~, [65]], 88, ~]]]', 66),
    ('initial-old-b', 'Read Lookup [[65], Indexed Insert [Fault [~, [65]], 89, Insert [Fault [~, [66]], 88, ~]]]', 65),
    ('suffix-old-a', 'Read Lookup [[65], Indexed Insert [[65 : Fault [~, [66]]], 89, Insert [[65 : Fault [~, [65]]], 88, ~]]]', 66),
    ('suffix-old-b', 'Read Lookup [[65], Indexed Insert [[65 : Fault [~, [65]]], 89, Insert [[65 : Fault [~, [66]]], 88, ~]]]', 65),
    ('hit-late-bucket-failure', 'Read Lookup [[65], Indexed Insert [Fault [~, [66]], 89, Insert [[65], 88, ~]]]', 66),
    ('hit-late-value-unused', 'Read Lookup [[65], Indexed Insert [[66], Fault [~, [66]], Insert [[65], 88, ~]]]', b'X'),
    ('hit-late-tail-unused', 'Read Lookup [[65], Indexed Insert [[66 : Fault [~, [66]]], 89, Insert [[65], 88, ~]]]', b'X'),
    ('hit-late-tail-needed', 'Read Lookup [[65], Indexed Insert [[65 : Fault [~, [66]]], 89, Insert [[65], 88, ~]]]', 66),
    ('collision-or-new-initial', 'Read Lookup [[65], Indexed Insert [Fault [~, [66]], 89, Insert [[65 : Fault [~, [65]]], 88, ~]]]', 66),
    ('third-initial', 'BucketHead Indexed Insert [Fault [~, [67]], 90, Insert [Fault [~, [66]], 89, Insert [Fault [~, [65]], 88, ~]]]', 66),
    ('singleton-unread-key', 'Exists Indexed Insert [Fault [~, [65]], 90, ~]', b'Y'),
    ('duplicate-other-key', 'Read Lookup [[66], Indexed Insert [[66], 89, Insert [[66], 88, ~]]]', 66),
    ('skip-duplicate-suffix', 'Read Lookup [[66], Indexed Insert [[65], 90, Insert [[65], 88, Insert [[66], 89, ~]]]]', b'Y'),
    ('first-bucket-order', 'BucketHead Indexed Insert [[66], 90, Insert [[65], 88, ~]]', b'A'),
]
HELPERS = b"""
Fault [_, [0]] => ~
Ignore _ => [89]
Exists [_ : _] => [89]
Read
    ~ => [45]
    [~] => [48]
    [x] => [x]
Present [_] => [89]
BucketHead [[key, _] : _] => [key]
Both ~ => Insert [[65,66], 89, Insert [[65], 88, ~]]
Duplicate ~ => Insert [[65], 90, Insert [[65], 88, ~]]
Topped ~ => Insert [[65], 88, Insert [[66], 89, ~]]
"""


# Use the complete nonempty suffix for uniqueness. One run puts every
# suffix under A. The other groups by a supplied initial, then emits the
# bucket and the payload of each row in the table's actual traversal order.
STRESS = b"""
Gather
    [~, back] => Indexed back
    [key :: [_ : more], back] => Gather [more, Insert [[65 : key], 88, back]]
Distribute
    [~, back] => Indexed back
    [key :: [_, value : more], back] => Distribute [more, Insert [key, value, back]]
DumpBuckets
    ~ => ~
    [[b, rows] : rest] => DumpRows [b, rows, DumpBuckets rest]
DumpRows
    [_, ~, tail] => tail
    [b, [[_, value] : more], tail] => [b, value : DumpRows [b, more, tail]]
Main [254 : xs] => Read Lookup [[65], Gather [xs, ~]]
Main [255 : xs] => DumpBuckets Distribute [xs, ~]
"""


def workload(n, spread):
    rng = random.Random(411)
    if not spread:
        return bytes([254]) + rng.randbytes(n), b'-'
    data, groups = bytearray([255]), {}
    for i in range(n):
        b, payload = rng.randrange(1, 65), rng.randrange(256)
        data.extend((b, payload))
        groups.setdefault(b, []).append(payload)
    expected = bytes(x for b, items in groups.items() for v in reversed(items) for x in (b, v))
    return bytes(data), expected


def program(module, index=True):
    header, rules = (ROOT/'src/Structure/Tree.vt').read_bytes().split(b'\n', 1)
    wrapper = b'\nIndexed rows => IndexLabels rows\n' if index else b'\nIndexed rows => rows\n'
    arms = ''.join(f'Main [{i}] => {body}\n' for i, (_, body, _) in enumerate(CASES))
    return (b'Yes No ' + header + b'\n' + rules + module.read_bytes()
            + wrapper + HELPERS + arms.encode('ascii') + STRESS)


def verify(out, compiler=RELEASE, vm=GUEST, prior=None):
    out.mkdir(parents=True, exist_ok=True)
    src, elf = out/'Table.vt', out/'Table.elf'
    module = prior or ROOT/'src/Structure/Name.vt'
    src.write_bytes(program(module, not prior))
    report = dict(module=digest(module), build=compile_file(compiler, src, elf, vm=vm), cases=[])
    probe = out/'marker-path'
    subprocess.run(['gcc', *FLAGS, '-DMARKER_PATH', ROOT/'tools/Guest.c', '-o', probe], check=True)
    pool = int.from_bytes(elf.read_bytes()[216:224], 'little')
    for i, (name, _, expected) in enumerate(CASES):
        data = bytes([i])
        success = isinstance(expected, bytes)
        result, stats = run(elf, data, vm=vm, status=int(not success), expect=expected if success else b'')
        item = dict(name=name, selector=i, guest=stats, result=result.hex())
        if not success:
            p = subprocess.run([probe, elf], input=data, capture_output=True, timeout=120)
            require(p.returncode == 1 and not p.stdout, name, 'marker probe failed')
            path, observed = map(json.loads, p.stderr.splitlines())
            require(observed == stats and stats['marker'] == expected and
                    len(path) == 5 and path[-1] == pool + 256*expected, name, path, expected)
            item.update(path=path, expected=expected)
        report['cases'].append(item)
    for spread, label in [(False, 'same'), (True, 'spread')]:
        samples = report[label] = {}
        for n in (0, 32, 128, 512, 1024):
            data, expected = workload(n, spread)
            _, samples[n] = run(elf, data, vm=vm, expect=expected)
        # A suspended reader per label would add 40 B per new entry.
        if not prior:
            require(samples[1024]['stack'] - samples[128]['stack'] < 40*(1024-128),
                    label, 'pending row per label', samples)
    record(out/'result.json', report)
    print('PASS', len(CASES), 'table observations and 10 label workloads')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--vm', type=Path, default=GUEST)
    parser.add_argument('--prior', type=Path, help='R1 Name.vt for the separate baseline comparison')
    args = parser.parse_args()
    verify(args.out, args.compiler, args.vm, args.prior)

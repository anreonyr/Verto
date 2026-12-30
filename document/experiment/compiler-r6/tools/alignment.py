"""Observe the actual packet alignment rules without encoding or binding registers."""
import argparse
from itertools import product
from pathlib import Path
import subprocess

from common import FLAGS, GUEST, ROOT, RELEASE, compile_file, digest, record, require, run
from legacy import internal_path
from meter import qword

# Echo every label and word with its unique ordinal. Padding has no ordinal.
# Match its complete symbolic or physical instruction, including both registers.
FIXTURE = b"""
Rows
    ~ => ~
    [0, n : rest] => [Label [n] : Rows rest]
    [1, n : rest] => [Word [n] : Rows rest]
Dump
    ~ => ~
    [[?Label, n] : rest] => [0, n : Dump rest]
    [[?Word, n] : rest] => [1, n : Dump rest]
    [[?Addi, 0, 0, 0]] => [2]
    [[?Addi, ?Zero, ?Zero, 0]] => [3]
Main [254 : xs] => Dump AlignCode Rows xs
Main [255 : xs] => Dump AlignStream Rows xs

Fault [_, [0]] => ~
Ignore _ => [89]
One [_ : _] => [89]
Two [_, _ : _] => [89]
Tail [_ : xs] => xs
"""

# Faults have distinct octets. The consumer chooses which part of the result
# is needed. No case passes a parity outside the two reachable bit values.
CASES = [
    ('fault-a', 'Fault [~, [65]]', 65),
    ('fault-b', 'Fault [~, [66]]', 66),
    ('unused', 'Ignore AlignCode Fault [~, [65]]', b'Y'),
    ('label-prefix', 'One AlignStream [[Label : Fault [~, [65]]] : Fault [~, [66]]]', b'Y'),
    ('word-prefix', 'One AlignCode [[Word : Fault [~, [65]]] : Fault [~, [66]]]', b'Y'),
    ('odd-prefix', 'Two AlignCode [Word [65], Label [Fault [~, [65]]] : Fault [~, [66]]]', b'Y'),
    ('even-prefix', 'Two AlignStream [Word [65], Word [Fault [~, [65]]] : Fault [~, [66]]]', b'Y'),
    ('unread-label', 'Dump Tail AlignCode [Label [Fault [~, [65]]]]', b''),
    ('unread-word', 'Dump Tail AlignStream [Word [Fault [~, [65]]]]', b'\x03'),
    ('label-payload', 'Dump AlignCode [Label [Fault [~, [65]]] : Fault [~, [66]]]', 65),
    ('label-tail', 'Dump Tail AlignCode [Label [Fault [~, [65]]] : Fault [~, [66]]]', 66),
    ('word-payload', 'Dump AlignStream [Word [Fault [~, [65]]] : Fault [~, [66]]]', 65),
    ('word-tail', 'Dump Tail AlignStream [Word [Fault [~, [65]]] : Fault [~, [66]]]', 66),
    ('tag-first', 'One AlignCode [[Fault [~, [65]] : Fault [~, [66]]] : Fault [~, [66]]]', 65),
    ('odd-tag', 'Two AlignStream [Word [Fault [~, [65]]], [Fault [~, [66]]] : Fault [~, [65]]]', 66),
    ('label-tag', 'Two AlignCode [Label [Fault [~, [66]]], [Fault [~, [65]]] : Fault [~, [66]]]', 65),
    ('no-padding', 'Dump AlignPackets [[Word [65], Word [66]], ., Fault [~, [65]]]', b'\x01A\x01B'),
    ('unused-register', 'Two AlignPackets [[Word [65]], ., Fault [~, [65]]]', b'Y'),
    ('needed-register', 'Dump Tail AlignPackets [[Word [65]], ., Fault [~, [65]]]', 65),
    ('tail-before-register', 'Dump Tail AlignPackets [[Word [65] : Fault [~, [66]]], ., Fault [~, [65]]]', 66),
]


def rules(module):
    """Copy Invert and the alignment rules. Supply Label, Addi and Zero in the caller header."""
    bits = (ROOT/'src/Structure/Bits.vt').read_bytes()
    layout = module.read_bytes()
    invert, align = b'\nInvert\n', b'\nAlignCode '
    require(bits.count(invert) == layout.count(align) == 1, 'unexpected alignment entry')
    return bits[bits.index(invert):] + layout[layout.index(align):]


def program(module):
    arms = ''.join(f'Main [{i}] => {body}\n' for i, (_, body, _) in enumerate(CASES))
    return (b'Label Word Addi Zero' + rules(module)
            + FIXTURE + arms.encode('ascii'))


def layouts():
    for selector, kind, padding in [(254, 'code', b'\x02'), (255, 'stream', b'\x03')]:
        for n in range(6):
            for tags in product((0, 1), repeat=n):
                data = bytes(b for i, tag in enumerate(tags) for b in (tag, 65+i))
                expected = data + (padding if sum(tags) % 2 else b'')
                shape = ''.join('LW'[t] for t in tags) or 'empty'
                yield kind, shape, bytes([selector])+data, expected


def verify(out, compiler=RELEASE, vm=GUEST, prior=None):
    out.mkdir(parents=True, exist_ok=True)
    module = prior or ROOT/'src/Target/Image/Relocation.vt'
    src, elf = out/'Alignment.vt', out/'Alignment.elf'
    src.write_bytes(program(module))
    build = compile_file(compiler, src, elf, vm=vm)
    del build['seconds']
    report = dict(module=digest(module), build=build, layouts={}, cases={})
    for kind, shape, data, expected in layouts():
        got, _ = run(elf, data, vm=vm, expect=expected)
        report['layouts'].setdefault(kind, {})[shape] = got.hex()

    probe = out/'marker-path'
    subprocess.run(['gcc', *FLAGS, '-DMARKER_PATH', ROOT/'tools/Guest.c', '-o', probe], check=True)
    pool = qword(elf.read_bytes(), 216)
    for i, (name, _, expected) in enumerate(CASES):
        success = isinstance(expected, bytes)
        data = bytes([i])
        got, stats = run(elf, data, vm=vm, status=int(not success), expect=expected if success else b'')
        row = report['cases'][name] = dict(selector=i, result=got.hex(), guest=stats)
        if not success:
            path = internal_path(probe, elf, data, stats)
            require(path[-1] == pool + 256*expected, name, path, expected)
            row.update(expected=expected, path=path)
    record(out/'result.json', report)
    print('PASS', sum(map(len, report['layouts'].values())), 'layouts and', len(CASES), 'alignment observations')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--vm', type=Path, default=GUEST)
    parser.add_argument('--prior', type=Path, help='R4 Relocation.vt for the baseline run')
    args = parser.parse_args()
    verify(args.out, args.compiler, args.vm, args.prior)

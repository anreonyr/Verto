#!/usr/bin/env python3
"""Check scope resolution and failure order in RV64I r6 compiler images.

Run inside compiler-r6 after make guest. The historical compiler suite still
checks all its markers. Here the address walk distinguishes an octet from a
symbol and from a byte sampled out of a heap pointer.
"""
import argparse
import json
from pathlib import Path
import subprocess

from common import ROOT, FLAGS, GUEST, RELEASE, R5, digest, record, require, run


# Different occurrences of the same spelling must remain separate. Repeated
# expansion of one declaration at a shared prefix must keep its identity.
GOOD = {
    'forward': ("Main _ => Read ?Apple\nRead !Apple => [65]", b'A'),
    'shared-prefix': ("Main _ => Read Apple\nRead !Apple\n    => [65]\n    => [66]", b'A'),
    'separate': ("Main _ => Read [[!Apple], [!Apple]]\nRead [x, x] => [65]\nRead _ => [66]", b'B'),
    'method': ("Main x => x -> Foo\n@A [item]\n    Foo => [item]", b'q'),
    'binding': ("Main x =>\n    a <- x\n    a", b'q'),
    'edit': ("Main x => x -> F\n@A [x]\n    F => $ { x => x }", b'q'),
}
# Single-error controls. Only octet errors have fixed numbers. Compiler
# symbol identities are calibrated on each image before testing mixtures.
SINGLE = {
    'apple': ("First _ => !Apple\nOther !Apple => ~", 65),
    'pear': ("Second _ => !Pear\nAnother !Pear => ~", 80),
    'missing-body': ("Blank x =>", 21),
    'missing-subject': ("Left x =>\n    _ => [65]", 70),
    'unknown-method': ("Undefined x => x -> Foo", None),
    'no-receiver': ("Unused _ => $", None),
}
# Adjacent syntax failures can precede a logically earlier declaration.
# Check both orders against single faults, including both rightmost choices.
PAIRS = [
    ('apple', 'pear', 'apple'),
    ('pear', 'apple', 'pear'),
    ('apple', 'missing-subject', 'missing-subject'),
    ('apple', 'missing-body', 'missing-body'),
    ('missing-body', 'apple', 'missing-body'),
    ('apple', 'unknown-method', 'unknown-method'),
    ('apple', 'no-receiver', 'no-receiver'),
    ('unknown-method', 'no-receiver', 'no-receiver'),
    ('no-receiver', 'unknown-method', 'unknown-method'),
    ('unknown-method', 'missing-body', 'missing-body'),
    ('missing-body', 'unknown-method', 'unknown-method'),
]
# These three historical frontend rejections have no expected marker.
HEAP = {
    'empty-binding': 'Main x =>\n    a <-\n    x',
    'wrong-receiver-edit': 'Main x => x -> F\n@A [x]\n    F => $ { #notx => 1 }',
    'whole-and-part': 'Main x => x -> F\n@A [x]\n    F => $ { x => x, #x => 2 }',
}


def source(body):
    return ('\n' + body + '\n').encode('ascii')


def verify(compiler, out, reference=None, vm=GUEST):
    out.mkdir(parents=True, exist_ok=True)
    probe = out/'marker-path'
    subprocess.run(['gcc', *FLAGS, '-DMARKER_PATH', ROOT/'tools/Guest.c', '-o', probe], check=True)
    report = dict(compiler=digest(compiler), reference=digest(reference) if reference else None,
                  accepted={}, rejected={}, differences=[])
    failures = report['differences']
    header = compiler.read_bytes()[:296]
    require(header[272:276] == b'VR6\1', 'expected an r6 compiler', compiler)
    heap = int.from_bytes(header[184:192], 'little')
    pool = int.from_bytes(header[216:224], 'little')
    slot = header[276]
    require(slot == 32 and pool == 0x03000000 and heap == 0x10000000, 'unexpected target')

    def positive(name, data, inp, expected):
        image, _ = run(compiler, data, vm=vm)
        require(image.startswith(b'\x7fELF\x02\x01'), name, 'missing image')
        if reference:
            baseline, _ = run(reference, data, vm=vm)
            require(image == baseline, name, 'compiled image differs')
        path = out/'example.elf'
        path.write_bytes(image)
        run(path, inp, vm=vm, expect=expected)
        report['accepted'][name] = dict(source=digest(data), elf=digest(image), result=expected.hex())

    def reject(name, data, wanted=None, kind='octet'):
        _, stats = run(compiler, data, vm=vm, status=1, expect=b'')
        result = subprocess.run([probe, compiler], input=data, capture_output=True, timeout=120)
        require(result.returncode == 1 and not result.stdout, name, 'probe rejection')
        path, observed = map(json.loads, result.stderr.splitlines())
        require(stats == observed and len(path) == 5 and (path[-1] >> 8 & 255) == stats['marker'],
                name, 'probe disagrees with plain execution')
        address = path[-1]
        if heap <= address < heap + stats['heap'] and (address - heap) % slot == 0:
            actual = 'heap'
        elif pool <= address < pool + 0x1000000 and (address - pool) % 256 == 0:
            actual = 'octet' if address < pool + 0x10000 else 'symbol'
        else:
            actual = 'unknown'
        report['rejected'][name] = dict(source=digest(data), path=path, kind=actual,
                                        marker=stats['marker'], heap_bytes=stats['heap'],
                                        expected_kind=kind, expected_address=wanted)
        if kind != actual or (wanted is not None and address != wanted):
            failures.append(dict(case=name, kind=actual, expected_kind=kind, address=address, expected=wanted))
        return address

    for name, (body, answer) in GOOD.items():
        positive(name, source(body), b'q', answer)
    for name, text, answer in json.loads((R5/'work/tests/Declarations.json').read_bytes()):
        head, body = text.split('\n', 1)
        data = (head + '\n//%v1\n' + body).encode('latin1')
        if isinstance(answer, str):
            positive('v1-' + name, data, b'', answer.encode('latin1'))
        else:
            reject('v1-' + name, data, pool + 256 * answer)
    for first, second in [('Apple', 'Pear'), ('Pear', 'Apple')]:
        data = source(f'Main _ => Tag [!{first},!{first},!{second},!{second}]\nTag _ => ~')
        reject('local-' + first, data, pool + 256 * ord(first[0]))
    reject('broken-header', b'A\rB\nMain x => x\n', pool + 256 * 179)
    single = {}
    prefix = 'Main x => x\n'
    for name, (body, octet) in SINGLE.items():
        want = pool + 256 * octet if octet is not None else None
        single[name] = reject(name, source(prefix + body), want, 'octet' if want else 'symbol')
    require(len(set(single.values())) == len(single), 'ambiguous single-error controls', single)
    for a, b, selected in PAIRS:
        data = source(prefix + SINGLE[a][0] + '\n' + SINGLE[b][0])
        reject(a + '+' + b, data, single[selected], 'octet' if SINGLE[selected][1] is not None else 'symbol')
    for name, body in HEAP.items():
        reject(name, source(body), kind='heap')
        reject(name + '-comment', source(';; abcdefghijklmnopqrst\n' + body), kind='heap')
    # Long, well-formed files still visit each row. The resulting code
    # is independent of the unused clauses. Check the actual stack slope.
    identity = source('Main x => x')
    code, _ = run(compiler, identity, vm=vm)
    report['repeated'] = {}
    for n in (256, 1024, 4096):
        data = identity + b'Ignored x => x\n' * n
        _, stats = run(compiler, data, vm=vm, expect=code)
        report['repeated'][n] = stats
    # The pre-R1 path used 160 bytes per clause. Leave ample room for
    # the separate tree traversal (currently 16 bytes per clause).
    samples = report['repeated']
    require(samples[4096]['stack'] - samples[1024]['stack'] < (4096-1024)*40,
            'suspended reader per declaration', samples)
    record(out/'result.json', report)
    print(len(report['accepted']), 'compiled and executed,', len(report['rejected']),
          'rejected,', len(failures), 'unexpected failure observations')
    require(not failures, failures)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--reference', type=Path)
    parser.add_argument('--vm', type=Path, default=GUEST)
    args = parser.parse_args()
    verify(args.compiler, args.out, args.reference, args.vm)

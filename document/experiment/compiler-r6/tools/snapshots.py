"""Compile phase-crossing observations and check both values and publication order."""
import argparse
from pathlib import Path
import sys

from common import GUEST, R5, RELEASE, compile_file, record, require
sys.path.append(str(R5 / 'tools'))
from rvstate import BASE, RW, execute


def program(address="['?', 'p']", saved='#x', fresh="['?', 'x']", extra='',
            width=8, middle='', change='p', spare=24, scratch='11,12,13,14,15,16,18,19'):
    return f"""
Platform ~ => [['x','p','q','a','b','s','y','r'], [{scratch}], [3]]
Location 'x' => ['D', {address}, {width}]
Location 'p' => ['R', 5]
Location 'u' => ['R', 5]
Location 'q' => ['R', 6]
Location 'a' => ['R', 7]
Location 'b' => ['R', 9]
Location 's' => ['M', {spare}, 8]
Location 'y' => ['D', ['+', ['?', 'p'], 8], 8]
Location 'r' => ['R', 4]
Location ['*', address] => ['D', address, 8]
Ignore _ => 99
Main [x,p,q,old,now,spare,y,r] =>
    before <- {saved}
    updated <- {change} {{ # => #q }}
    after <- {fresh}
    result <- [old {{ # => before }}, now {{ # => after }}]
    [';', [updated{extra}], {middle or 'result'}]
"""


def verify(out, compiler, vm):
    cases = {}
    # Addresses in the expected event stream are relative to x8.
    def check(name, events, pair=(17, 34), p=0, q=8, status=0, **options):
        key = 'snapshot-' + name
        path = out / (key + '.vt')
        path.write_text(program(**options), encoding='ascii')
        elf = path.with_suffix('.elf')
        compilation = compile_file(compiler, path, elf, vm=vm)
        regs = list(range(32))
        regs[5], regs[6], regs[8] = BASE + p, BASE + q, BASE
        memory = bytearray(4096)
        def put(off, value):
            start = BASE - RW + off
            memory[start:start+8] = value.to_bytes(8, 'little')
        for off, value in [(0,17), (8,34), (16,51), (32,BASE), (40,BASE+8)]:
            put(off, value)
        result = execute(elf.read_bytes(), regs, bytes(memory), trace=True)
        actual = []
        for event in result.trace:
            if 'access' in event:
                actual.append((event['access'], event['address'] - BASE, event['width']))
            elif 'result' in event:
                dest = event['asm'].split()[1].split(',')[0]
                if dest in ('x5', 'x4'):
                    actual.append(dest)
        for event in events:
            if isinstance(event, tuple) and event[0] == 'write':
                put(event[1], 55)
        require(result.status == status and actual == events and result.memory == memory,
                key, result.status, actual, events)
        require(result.regs[3] == 3 and result.regs[8] == BASE, key, 'protected input')
        if not status:
            require((result.regs[7], result.regs[9]) == pair and
                    result.regs[28:] == [*pair, 7, 9], key, result.regs, pair)
        run = dict(status=status, events=actual, outputs=result.regs[28:],
                   p=p, q=q, expected=pair if not status else None)
        cases[key] = dict(compilation=compilation, runs=[run])

    def read(offset, width=8):
        return ('read', offset, width)
    a, b, c = read(0), read(8), read(16)
    basic = [a, 'x5', b]
    check('form', basic, scratch='11,12')
    check('store', [a, ('write',24,8), 'x5', b], extra=', spare { # => 55 }')
    check('alias', basic, address="['?', 'u']")
    check('left', basic, p=-8, q=0, address="['+', ['?', 'p'], 8]")
    check('right', basic, p=-8, q=0, address="['+', 8, ['?', 'p']]")
    check('nested', [read(32), a, 'x5', read(40), b], p=32, q=40,
          address="['?', ['*', ['?', 'p']]]")
    check('sum', [b, a, 'x5', b], (51,34), saved="['+', #y, #x]")
    check('mixed', basic, (51,34), saved="['+', #x, ['?', 'x']]")
    check('shared', basic, (34,34), saved="['+', #x, #x]")
    check('twice', [a, 'x5', 'x5', c], (17,51),
          middle="[';', [p { # => ['+', ['?', 'p'], 8] }], result]")
    for w in (1,2,4):
        check('width'+str(w), [read(0,w), 'x5', read(8,w)], width=w)
    # Saving a pointer does not freeze its pointee. Both loads must follow publication.
    check('pointer', ['x5', a, b], saved="['?', ['*', #p]]")
    check('pointer-store', [('write',0,8), 'x5', a, b], (55,34), spare=0,
          saved="['?', ['*', #p]]", extra=', spare { # => 55 }')
    check('late', ['x4', a, 'x5', b], change='r',
          middle="[';', [p { # => #q }], result]")
    check('unrelated', ['x4', a, a], (17,17), change='r')
    check('discarded', ['x5', b], (99,34), p=1, saved="Ignore #x")
    check('bad-old', [], p=1, status=3)
    check('bad-new', [a,'x5'], q=1, status=3)
    return cases


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--vm', type=Path, default=GUEST)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    cases = verify(args.out, args.compiler, args.vm)
    record(args.out / 'result.json', cases)
    print('PASS', len(cases), 'snapshot programs')

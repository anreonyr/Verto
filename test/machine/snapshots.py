"""Independent checks of saved versions, changing addresses and memory order."""
from pathlib import Path
import random

from .rvstate import BASE, RW, WINDOW, MASK, execute
from .states import check as require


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


def verify(compile_program, *, compare=None):
    cases = {}
    # Addresses in the expected event stream are relative to x8.
    def check(name, events, pair=(17, 34), p=0, q=8, status=0, **options):
        image = compile_program(program(**options).encode('ascii'))
        cases[name] = image
        regs = list(range(32))
        regs[5], regs[6], regs[8] = BASE + p, BASE + q, BASE
        memory = bytearray(4096)
        def put(off, value):
            start = BASE - RW + off
            memory[start:start+8] = value.to_bytes(8, 'little')
        for off, value in [(0,17), (8,34), (16,51), (32,BASE), (40,BASE+8)]:
            put(off, value)
        result = execute(image, regs, bytes(memory), trace=True)
        if compare:
            compare(image, regs, bytes(memory), result)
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
                name, result.status, actual, events)
        require(result.regs[3] == 3 and result.regs[8] == BASE, name, 'protected input')
        if not status:
            require((result.regs[7], result.regs[9]) == pair and
                    result.regs[28:] == [*pair, 7, 9], name, result.regs, pair)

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
    for name in ('Versions', 'NoRead'):
        path = Path(__file__).resolve().parents[1] / 'runtime' / (name + '.vt')
        image = compile_program(path.read_bytes())
        for value in (0, 0x9df5a1cc41720381, MASK):
            regs = list(range(32))
            regs[8] = BASE
            regs[9 if name == 'Versions' else 6] = value
            ptr = BASE + 24 - RW
            mem = bytes(range(256)) * 16
            saved = int.from_bytes(mem[ptr:ptr+8], 'little')
            result = execute(image, regs, mem, trace=True)
            traffic = [(a['access'], a['address'], a['width'], int(a['value'], 16))
                       for a in result.trace if 'access' in a]
            expected = [('write', BASE+24, 8, value)]
            if name == 'Versions':
                expected = [('read', BASE+24, 8, saved)] + expected + [('read', BASE+24, 8, value)]
                require(result.regs[5:7] == [saved, value], name, result.regs)
            require(result.status == 0 and result.regs[7:9] == regs[7:9] and traffic == expected
                    and result.memory == mem[:ptr] + value.to_bytes(8, 'little') + mem[ptr+8:],
                    name, traffic)
    print('PASS', len(cases), 'address and publication sequences, six alias and discarded reads')
    random_states(cases, compare=compare)


CASES = ('form', 'alias', 'left', 'right', 'nested', 'pointer', 'pointer-store',
         'store', 'sum', 'mixed', 'shared', 'width1', 'width2', 'width4')


def random_states(images, seed=39, *, compare=None):
    rng = random.Random(seed)
    for name in CASES:
        image = images[name]
        width = int(name[-1]) if name.startswith('width') else 8
        for i in range(256):
            regs = [0] + [rng.getrandbits(64) for _ in range(31)]
            regs[8] = BASE
            memory = bytearray(rng.randbytes(WINDOW))

            def read(address, size=8):
                offset = address - RW
                return int.from_bytes(memory[offset:offset+size], 'little')

            def write(address, value):
                offset = address - RW
                memory[offset:offset+8] = value.to_bytes(8, 'little')

            # Reserve a second word for the sum. Force both window edges,
            # identical pointers and writes to an address used by a load.
            a, b = (RW + 8 * rng.randrange(WINDOW // 8 - 1) for _ in range(2))
            if i % 7 == 0:
                b = a
            if i < 3:
                a, b = [(RW, RW+WINDOW-8), (BASE+24, BASE+24), (BASE, BASE+24)][i]
            p, q = a, b
            if name in ('left', 'right'):
                p, q = a-8, b-8
            if name == 'nested':
                p, q = RW+32, RW+40
                write(p, a)
                write(q, b)
            regs[5:7] = p, q
            result = execute(image, regs, bytes(memory))

            if compare:
                compare(image, regs, bytes(memory), result)

            # Compute expected contents directly before and after publication.
            old = read(a, width)
            extra = read(a+8) if name == 'sum' else 0
            if name == 'store':
                write(BASE+24, 55)
            if name == 'pointer-store':
                write(BASE, 55)
                old = read(a)
            now = read(b, width)
            if name == 'shared':
                extra = old
            if name == 'mixed':
                extra = now
            probes = [(old + extra) & MASK, now, 7, 9]
            if (result.status or result.regs[5] != q or result.regs[28:] != probes
                    or result.memory != memory):
                raise ValueError(name, seed, i, a, b, result.status, result.regs[28:], probes)
    print('PASS', len(CASES) * 256, 'snapshot states, seed', seed)

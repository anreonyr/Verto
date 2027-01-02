"""Observe the same incoming content through words, bits and saved fields."""
from .packet import BASE, MASK
from .states import Tests, source, write, check


def verify(compile_program, execute):
    t = Tests(compile_program, execute)
    cases = [0, 1, 5, MASK, 0x8123456789ABCDEF, 0xA000000000000000]
    cases += [1 << i for i in range(64)]
    cases += [t.rng.getrandbits(64) for _ in range(8)]

    def field(name, rules, expect, inputs=cases):
        t.build(name, source(f"@Registers [a,b]\nMain [x,y] => y {{ # => Get (#x) }}\n" + rules))
        for value in inputs:
            r, m = t.state()
            r[5] = value
            t.verify(r, m, changed={6: expect(value)}, probes=[6], accesses=[])

    field('head', 'Get [a : _] => a', lambda x: x >> 63)
    field('last', 'Get [' + '_, ' * 63 + 'a] => [a]', lambda x: x & 1)
    field('tail', 'Get [_ : xs] => xs', lambda x: x & (MASK >> 1))
    field('middle', 'Get [' + '_, ' * 25 + 'a,b,c,d,e : _] => [a,b,c,d,e]', lambda x: x >> 34 & 31)
    field('join', 'Get [a,b,c,d : _] => [d,a,*,b,c,.,a]',
          lambda x: (x >> 60 & 1)*64 + (x >> 63)*33 + 16 + (x >> 61 & 3)*4)
    field('repeat', 'Get [a,a : _] => (*)\nGet _ => (.)', lambda x: int(x >> 62 in (0,3)))
    field('prefix', 'Get [*,.,* : _] => (*)\nGet _ => (.)', lambda x: int(x >> 61 == 5))
    field('rebuild', 'Get [a : xs] => [a : xs]', lambda x: x)
    field('shape', 'Get [a] => (*.)\nGet [a : _] => (*)\nGet _ => (.)', lambda x: 1)
    field('short', 'Get (*.*) => (*)\nGet _ => (.)', lambda x: 0)
    field('consumed', 'Get [a : tail] => Test [a, tail]\nTest [*, [.,* : _]] => (*)\nTest _ => (.)',
          lambda x: int(x >> 61 == 5))
    field('equal-tree', 'Get x => Eq [x, (*.*)]\nEq [a,a] => (*)\nEq _ => (.)', lambda x: 0)
    field('bit-value', 'Get [a : _] => IsSet a\nIsSet * => *\nIsSet . => .', lambda x: x >> 63)
    t.build('overflow', source('@Registers [a,b]\nMain [#[a : tail], y] => y { # => [a,a : tail] }'), 'E07')

    # A full literal and a dynamically supplied equal tree must read memory once.
    word = 0x9501800070001221
    bits = '(' + ''.join('*' if x == '1' else '.' for x in f'{word:064b}') + ')'
    for name, rules in [
        ('literal', f'Get {bits} => (*)\nGet _ => (.)'),
        ('computed', f'Get x => Eq [x, {bits}]\nEq [a,a] => (*)\nEq _ => (.)'),
    ]:
        t.build(name, source("Platform ~ => [[['M',(..),(...*....)], ['R',(.**.....)]]]\nMain [x,y] => y { # => Get (#x) }\n" + rules))
        for value in [word, *(word ^ (1 << i) for i in range(64))]:
            r, m = t.state()
            write(m, BASE, 8, value)
            t.verify(r, m, changed={6: int(value == word)}, probes=[6], accesses=[('read', BASE, 8)])

    # Repeated suffixes compare only the low 63 positions. One word
    # read per input suffices even when the last position differs.
    t.build('equal-suffix', source("""
        Platform ~ => [[['M',(..),(...*....)], ['M',(*...),(...*....)], ['R',(.**.....)]]]
        Main [#[_ : same], #[_ : same], y] => y { # => (*) }
        Main [_,_,y] => y { # => (.) }
    """))
    for delta in [0, 1, 1 << 62, 1 << 63, MASK]:
        r, m = t.state()
        write(m, BASE, 8, word)
        write(m, BASE + 8, 8, word ^ delta)
        t.verify(r, m, changed={6: int(delta in (0, 1 << 63))},
                 accesses=[('read', BASE, 8), ('read', BASE + 8, 8)])

    # A mismatch must stop before a suspended failure in the tail.
    t.build('lazy-tail', source("""
        @Registers [x, y]
        Main [x,y] => y { # => Eq [#x, [* : Bad ~]] }
        Eq [a, a] => (*)
        Eq _ => (.)
        Bad [_] => ~
    """))
    for x in [0, MASK]:
        r, m = t.state()
        r[5] = x
        t.verify(r, m, status=18 if x else 0, changed={} if x else {6: 0}, accesses=[])

    # Narrow reads still expose the zero-extended machine word.
    t.build('narrow', source("Platform ~ => [[['M',(..),(*.......)], ['R',(.**.....)]]]"
                            "\nMain [#[a, " + "_, " * 55 + "b : _], y] => y { # => [a, b] }"))
    for x in [0, 127, 128, 255]:
        r, m = t.state()
        write(m, BASE, 1, x)
        t.verify(r, m, changed={6: x >> 7}, accesses=[('read', BASE, 1)])

    # Inspecting only shape must neither map an unused Site nor validate its address.
    t.build('shape-only', source("""
        Platform ~ => [['x', ['R',(.**.....)]]]
        Main [#[a : rest], y] => y { # => (***) }
    """))
    r, m = t.state()
    t.verify(r, m, changed={6: 7}, accesses=[])
    t.build('guard-order', source("""
        Platform ~ => [[['M',(..),(...*....)], ['M',(*...),(...*....)], ['R',(.**.....)]]]
        Main [#[*,. : _], #[.,* : _], y] => y { # => (*..*) }
        Main [_,_,y] => y { # => (***) }
    """))
    for a in range(4):
        for b in range(4):
            r, m = t.state()
            write(m, BASE, 8, a << 62)
            write(m, BASE + 8, 8, b << 62)
            t.verify(r, m, changed={6: 9 if a == 2 and b == 1 else 7},
                     accesses=[('read', BASE, 8)] + ([('read', BASE + 8, 8)] if a == 2 else []))
    t.build('late-fault', source("""
        Platform ~ => [[['R',(*.*.....)], 'z', ['R',(.**.....)]]]
        Main [#[* : _], #[. : _], y] => y { # => (*) }
        Main [_,_,y] => y { # => (*.) }
    """))
    for x in [0, MASK]:
        r, m = t.state()
        r[5] = x
        t.verify(r, m, status=12 if x else 0, changed={} if x else {6: 2}, accesses=[])
    t.build('two-reads', source("""
        Platform ~ => [[['M',(..),(...*....)], ['M',(*...),(...*....)], ['R',(.**.....)]]]
        Main [#[_,a,b : _], #[_,c,d : _], y] => y { # => [c,a,d,b] }
    """))
    r, m = t.state()
    write(m, BASE, 8, 3 << 61)
    write(m, BASE + 8, 8, 2 << 61)
    t.verify(r, m, changed={6: 13}, accesses=[('read', BASE + 8, 8), ('read', BASE, 8)])
    t.build('snapshot',source("""
        Platform ~ => [['x','p','q','o','n']]
        Location 'x' => ['D',['?', 'p'],(...*....)]
        Location 'p' => ['R',(*.*.....)]
        Location 'q' => ['R',(.**.....)]
        Location 'o' => ['R',(***.....)]
        Location 'n' => ['R',(*..*....)]
        Main [#[a,b : _],p,q,o,n] =>
            [';', [p { # => #q }], [o { # => [a, b] }, n { # => ['?', 'x'] }]]
    """))
    r, m = t.state()
    r[5], r[6] = BASE, BASE + 8
    write(m, BASE, 8, 2 << 62)
    write(m, BASE + 8, 8, 34)
    out = t.verify(r, m, changed={5:BASE + 8, 7: 2, 9: 34}, probes=[7, 9],
                 accesses=[('read', BASE, 8),('read', BASE + 8, 8)])
    order = [event.get('address', 'x5') for event in out.trace if 'access' in event or event.get('register') == 5]
    check(order == [BASE, 'x5', BASE + 8], order)
    print('PASS incoming bit strings', len(t.items), 'sources', t.count, 'executions', t.rejected, 'rejections')

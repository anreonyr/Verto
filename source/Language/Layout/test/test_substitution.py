"""Observe the same captures as arguments, projected values and final targets."""
from itertools import product
from pathlib import Path

from check_cpu import code, run_case, stats

OCTETS = range(256)
FORM = '\nForm #v => v\n'
HAS = '\nHas @_ => *\nHas _ => .\n'


def read(source, want, inputs=OCTETS):
    result = want if callable(want) else lambda _: want
    run_case(source, inputs, result=result, writes=lambda _: [])


def contexts():
    # A width constrains only the selected occurrence, even when the
    # neighbouring field has a different extent. A short field falls through.
    for pattern, hit in [('(a[8],_)', '(x,y)'), ('(_,a[8])', '(y,x)')]:
        for args in ('(x,y)', '(y,x)'):
            program = f'F s[16] :: [x[8],y[4]] => Pick {args}\nPick {pattern} => *\nPick (_,_) => .'
            read(program, int(args == hit))

    # Both apparent two-bit strings depend on input bits 1 and 2. Only the
    # second one starts a fresh logical interval at zero.
    virtual = ('F x[8] => Start Form x' + FORM +
               'Start [b[2]@1] => Turn (b,Form b)\nTurn (old,r[2]) => ')
    read(virtual + '(Grab old,Grab r)\nGrab [z[1 2]] => z', lambda x: (x >> 2 & 1) | (x & 2))
    read(virtual + '(Has old,Has r)' + HAS, 0)
    read(virtual + 'Same (old,r,old,r)\nSame ($c,$c,#v,#v) => *\nSame (_,_,_,_) => .', 1)

    # Size, base, offset and alignment are just subpatterns of descriptors.
    head = 'F s[8] :: [x[8 8]] => Use (x,x)\nUse (old,r[8 1]) => '
    read(head + 'Same (old,r,old,r,old,r)\n'
         'Same (@p,@p,$(n,_,_),$(n,_,_),#v,#v) => *\nSame (_,_,_,_,_,_) => .', 1)
    read(head + 'Same (old,r)\nSame ($c,$c) => *\nSame (_,_) => .', 0)
    read(head + 'Align old\nAlign $(_,a,_) => i32 a', 8)
    read(head + 'Align r\nAlign $(_,a,_) => i32 a', 1)
    pair = 'F s[8] :: [x[4], y[4]] => '
    read(pair + 'Where (x,y)\nWhere (@(base,_),@(base,p)) => i32 p', 4)
    read(pair + '(Has (x,y),Has (x,~,y))' + HAS, 1)
    read(pair + 'Together ((x,y),(x,~,y))\nTogether ($c,$c) => *\nTogether (_,_) => .', 0)
    read(pair + 'Together ((x,y),(x,~,y))\nTogether (#v,#v) => *\nTogether (_,_) => .', 1)

    # A recut uses the whole argument. Extracting the payload first loses
    # its padding. No physical reads may be inferred from an unbounded tail.
    padded = ('F x[8] => Use Form x' + FORM +
              'Use r :: [lo[1],6,hi[1]] => (Original r,Form r)\n'
              'Original [v[8]] => v')
    read(padded, lambda x: x | ((x & 1) << 8) | ((x & 128) << 2))
    read('F s[8] :: [8] => Cut s\nCut [z[8]] => z', lambda x: x)
    tail = Path('examples/BitTail.vt').read_text().replace('=> xs', '=> Probe xs')
    for pattern, want in [('@_', 1), ('$_', 0), ('#_', 0), ('[x[1]]', 0)]:
        read(tail + f'\nProbe {pattern} => *\nProbe _ => .', want)
    # The logical origin determines whether the second bit can align.
    for width, cut, expected in [(1,'a[2]',0), (1,'a[1 2]',0), (2,'a[1],b[1 2]',1),
                                 (2,'a :: [b[2]],c[1]',0),
                                 (2,'a[1 2]@0',0), (2,'a[1 2]@1',1)]:
        read(f'F s[8] :: [x[{width}]@1] => Cut x\nCut [{cut}] => *\nCut _ => .', expected)
    run_case('F s[8] :: [a,b] => s{a => Form(***)}' + FORM, OCTETS,
             edit=lambda x: x | 7, writes=lambda _: [(0,1)])
    print('PASS logical origins, descriptor subpatterns, padding, empty members and open tails')


def form_tails():
    # A tail of a projected row compares by content, even at another Site.
    pair = 'F s[8] :: [x[4],y[4]] => Use (x,y)\nUse '
    fallback = ' => *\nUse (_,_) => .'
    read(pair + '(#((_) t),#((_) u)) => (t,u)', lambda x: (x >> 1 & 7) | (x >> 5 << 3))
    for pattern in ('(#((_) t),#((_) t))', '(#(_,u,v,w),#(_,u,v,w))'):
        read(pair + pattern + fallback, lambda x: (x >> 1 & 7) == (x >> 5))

    # As in Core, only a complete Form normalizes a singleton to an atom.
    # Even a successful unification must preserve the tail's pair boundary.
    read('F s[8] :: [x[2],y[2]] => Use (x,y)\n'
         'Use (#((_) t),#((_) t)) => One t\nUse (_,_) => .\n'
         'One (_) => *\nOne _ => .', lambda x: (x >> 1 & 1) == (x >> 3 & 1))
    for args, pattern in [('(x,y)', '(#((_) t),#t)'), ('(y,x)', '(#t,#((_) t))')]:
        call = ' => Use ' + args + '\nUse ' + pattern + fallback
        read('F s[8] :: [x[4],y[3]]' + call, lambda x: (x >> 1 & 7) == (x >> 4 & 7))
        read('F s[8] :: [x[2],y[1]]' + call, 0)
    read('Bit :: .\nBit :: *\nF s[8] :: [x[2]] => Tail x\nTail #((_) t) => Pick t\n'
         'Pick x :: Bit => *\nPick _ => .', 0)
    read('F s[8] :: [x[2],y[1]] => Tail (x,y)\nTail (#((_) t),#a) => Same (t,a)\n'
         'Same ($c,$c) => *\nSame (_,_) => .', 0)
    print('PASS projected tail equality, argument order and singleton boundaries')


def constructions():
    # Matching an explicitly named product and cutting a projected value
    # remain distinct from opening an ordinary group or a raw atom.
    read('Bit :: .\nBit :: *\nPair :: (Bit,Bit)\n'
         'F s[8] :: [x[2]] => Cut (x,x)\n'
         'Cut (old,r :: [a[1],b[1]]) => (Named old,Named r)\n'
         'Named v :: Pair => *\nNamed _ => .', 1)
    read('F x[8] => (Cut *,Cut Form *)' + FORM +
         'Cut [a[1]] => *\nCut _ => .', 2)
    print('PASS named product and literal recut boundaries')


def legal_updates():
    head = 'F s[8] :: [x[4],y[4]] => U '
    same = head + '(x,x)\nU r :: (a,b) => '
    read(same + '(a,b)', lambda x: (x & 15) * 17)
    read(same + '(r{a => (****), b => (....)})', 15)
    for name in ('a', 'b'):
        run_case(same + 'r{' + name + ' => (****)}', OCTETS,
                 edit=lambda x: x | 15, writes=lambda _: [(0,1)])
        run_case(same + 'r{' + name + ' => ' + name + '}', OCTETS,
                 edit=lambda x: x, writes=lambda _: [])
    # Disjoint fields can share a byte and move in either direction.
    run_case(head + '(y,x)\nU r :: (a,b) => r{a => b,b => a}', OCTETS,
             edit=lambda x: (x >> 4) | ((x & 15) << 4))
    run_case('F s[8] :: [x[1]@0,z[1]@7] => U (x,z)\n'
             'U r :: (a,b) => r{a => b,b => a}', OCTETS,
             edit=lambda x: (x & 126) | (x >> 7) | ((x & 1) << 7))
    mixed = head + '(x,Form y)' + FORM + 'U r :: (a,b) => '
    run_case(mixed + 'a{a => (****)}', OCTETS, edit=lambda x: x | 15)
    code(mixed + 'r{a => (****)}', deny=True)
    code(mixed + 'b{b => (****)}', deny=True)
    # Bare erases padding. Only the original physical group can be a target.
    run_case('F s[8] :: [8] => s{s => s}', OCTETS, edit=lambda x: x, writes=lambda _: [])
    code('F x[8] => Use Form x' + FORM + 'Use r :: [8] => r{r => r}', deny=True)
    code('F x[8] => U ~\nU r => r{r => ~}', deny=True)
    print('PASS repeated reads, single-occurrence writes, disjoint swaps, pure and mixed results')


def conflicts():
    # Different occurrence labels can still denote the very same input bits.
    # Validate explicit targets before eliminating self-copies or equal stores.
    head = 'F s[8] :: [x[8]] => U (x,x)\nU r :: (a,b) => r'
    for edit in ['{a => (********), b => (........)}', '{b => (........), a => (********)}',
                 '{a => (********), b => (********)}', '{a => (********), b => b}',
                 '{a => a, b => b}', '{a => b, b => a}', '{r => (********, ........)}']:
        code(head + edit, deny=True)
    # Opening a common Form must keep both original occurrences for edits.
    code(head.replace('(a,b)', '(a :: #v,b :: #v)') +
         '{a => (********), b => (........)}', deny=True)
    for args, edit in [('(s,x)', '{a => (********), b => (....)}'),
                       ('(x,s)', '{a => (....), b => (********)}')]:
        code('F s[8] :: [x[4],y[4]] => U ' + args +
             '\nU r :: (a,b) => r' + edit, deny=True)
    # Overlap introduced by recutting a second argument, with neither target
    # containing the other. The adjacent case must remain legal.
    cut = ('F s[16] :: [x[8],y[8]] => Cut (x,s)\n'
           'Cut (left,[right[8]@8]) => U (left,right)\n'
           'U r :: (a,b) => r{a => (********),b => (........)}')
    run_case(cut, [0, 0x1234, 0xffff], edit=lambda _: 255)
    code(cut.replace('@8', '@4'), deny=True)
    tail = Path('examples/BitTail.vt').read_text().split('=> xs')[0]
    update = '\nPut r :: (a,b) => r{a => a,b => b}'
    code(tail + '=> Put (xs,xs)' + update, deny=True)
    run_case(tail + '=> Put (x,xs)' + update, OCTETS, edit=lambda x: x, writes=lambda _: [])
    print('PASS repeated, containing and partially overlapping final targets rejected')


def selections():
    # Low nibble = original bindings. High nibble supplies independent
    # replacement bits. Compile each ordered selection once for all values.
    head = 'F s[8] :: [a[1],b[1],c[1],d[1],i[1],j[1],k[1],l[1]] => '
    reads = writes = denied = 0
    for n in range(5):
        inputs = range(16 << n)
        for order in product(range(4), repeat=n):
            row = '~' if not order else '(' + ','.join('abcd'[p] for p in order) + ')'

            def selected(x):
                return sum(((x >> p) & 1) << i for i, p in enumerate(order))

            read(head + row, selected, inputs)
            reads += len(inputs)
            if not n:
                continue
            targets = ','.join('wxyz'[:n])
            updates = ','.join(f'{u} => {v}' for u, v in zip('wxyz'[:n], 'ijkl'))
            args = ','.join('ijkl'[:n])
            src = head + f'Put ({row},{args})\nPut (r :: ({targets}),{args}) => r{{{updates}}}'
            if len(set(order)) < n:
                code(src, deny=True)
                denied += 1
                continue

            mask = sum(1 << p for p in order)

            def replaced(x):
                bits = sum(((x >> (4 + i)) & 1) << p for i, p in enumerate(order))
                return (x & ~mask) | bits

            run_case(src, inputs, edit=replaced)
            writes += len(inputs)
    assert (reads, writes, denied) == (74896, 10112, 276)
    print('PASS ordered selections', reads, 'reads,', writes, 'updates,', denied, 'overlapping programs rejected')


if __name__ == '__main__':
    contexts()
    form_tails()
    constructions()
    legal_updates()
    conflicts()
    selections()
    print('PASS substitution', dict(stats))

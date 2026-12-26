"""The right child can be a leaf. Observe it before, during and after a cut."""
from check_cpu import code, run_case as run
from pathlib import Path

helpers = Path('../source/Library/ProjectFields.vt').read_text()
fields = 'Read s[8] :: [x[1], y[1], z[1]] => '
pair = 'Bit :: .\nBit :: *\nPair :: (Bit : Bit)\nRead p :: Pair => '
inputs = range(256)


def constant(program, expected):
    run(program, inputs, result=lambda _: expected)


# All arguments are single values. A bare tail remains distinct from
# a singleton even when their Form and their physical extents agree.
classify = '''
Case
    (*, .) => .
    (* : .) => *
    _ => .
'''
for term, expected in (('(* : .)', 1), ('(*, .)', 0), ('(* : (.))', 0)):
    constant(fields + 'Case ' + term + classify, expected)
run(pair + 'Case p' + classify, inputs, result=lambda x: (x & 3) == 1)
run(pair + 'Right p\nRight (_ : r) => r', inputs, result=lambda x: x >> 1 & 1)
run(pair + 'OffsetOfTail p\nOffsetOfTail (_ : r) => Offset r\n' + helpers,
    inputs, result=lambda _: 1)
run(pair + 'Swap p\nSwap s :: (a : b) => s{a => b, b => a}', inputs,
    edit=lambda x: (x & ~3) | (x & 1) << 1 | (x >> 1 & 1))

# The physical descriptor lists fields in order. A nonempty final
# right child is one more field; no new group is inferred around it.
for entry, value in ((pair, 'p'), (fields, '(x : y)'), (fields, '(* : .)')):
    constant(entry + 'Last ' + value +
             '\nLast $(2, _, ((0, (1, _, ())), (1, (1, _, ())))) => *', 1)
    constant(entry + 'SameCell (' + value + ', (*, .))\n' + helpers, 1)
    constant(entry + 'Size ' + value + '\n' + helpers, 2)

for arg, expected in [('(x : y)', 1), ('(x, y : z)', 1), ('(x : z)', 0),
                      ('(y : x)', 0), ('(x : x)', 0), ('(x : .)', 0)]:
    constant(fields + 'Located ' + arg + '\nLocated @_ => *\nLocated _ => .', expected)
constant(fields + 'SameForm ((* : .), (*, .))\n' + helpers, 1)
run(fields + 'Again (x : y)\nAgain [lo[1], hi[1]] => hi', inputs,
    result=lambda x: x >> 1 & 1)
run(fields + 'Last (x, y : z)\nLast (_, _ : tail) => tail', inputs,
    result=lambda x: x >> 2 & 1)
# Both sides of the rule enforce one delimiter and one right subtree.
for term in ('(: *)', '(* :)', '(* : . : *)', '(* : ., *)', '(, * : .)',
             '(*, : .)', '(* : .,)'):
    code(fields + term, True)
    code(fields + 'x\nUnused ' + term + ' => *', True)
print('PASS layout pairs: tail structure, both descriptors, Site, Form, recut and writes')

# Only the entry reads a physical field. Halve and its helpers see a
# plain sequence with no Site. Two elements of scan consume one of xs.
halves = """
Form #v => v
Swap xs => Halve (xs,xs,())
Halve
    ((),right,rev) => Join (right,Reverse(rev,()))
    ((_, _ : scan),(x : xs),rev) => Halve (scan,xs,(x : rev))
Reverse
    ((),acc) => acc
    ((x : xs),acc) => Reverse (xs,(x : acc))
Join
    ((),ys) => ys
    ((x : xs),ys) => (x : Join(xs,ys))
"""


def pure(n):
    return f'F s[{n}] :: [q[{n}]] => Swap Form q\n' + halves


for width in (4, 6, 8, 12):
    mask = (1 << width) - 1
    values = [0, mask, mask << width, 0x555555, 0x123456, 0xffffff]
    values.extend(1 << i for i in range(2 * width))
    actual = run(pure(2 * width), values,
                 result=lambda x: ((x & mask) << width) | ((x >> width) & mask))
    assert actual == code(f'F s[{2 * width}] :: [a[{width}], b[{width}]] => (b, a)')
    code(pure(2 * width - 1), True)

# A constant and a chain of unknown equalities use the same propagation.
# Reordering assignments changes neither the cut nor the result.
for changes in ('a => b, b => c, c => (****)', 'c => (****), b => c, a => b'):
    update = ' => s{' + changes + '}'
    inferred = 'F s[16] :: [a, b, c, d]' + update
    explicit = 'F s[16] :: [a[4], b[4], c[4], d[4]]' + update
    assert code(inferred) == code(explicit)
    run(inferred, range(0, 65536, 257), edit=lambda x: (x & 0xf000) | 0xf00 | (x >> 4 & 255))
print('PASS pure bisection, exact cuts, odd rejections and width propagation')

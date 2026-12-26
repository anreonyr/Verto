"""Which observations can be reconstructed from the physical cut alone?"""
from pathlib import Path
import sys

from check_cpu import code, run_case
from support import ROOT, execute, target

sys.path.insert(0, str(ROOT / 'test'))
from compare_core import inspect


def table(src):
    return execute(target('map'), (src + '\n').encode()).decode().splitlines()


def constant(src, expected):
    run_case(src, [0, 0xff, 0x123456789abc], result=lambda _: expected, writes=lambda _: [])


# Factor a descriptor into two ordinary values. The second has one
# requirement per occurrence. The empty child of (()) denotes a padded group.
factor = """
Space (w, _, kids) => (w,Places kids)
Places
    () => ()
    (()) => (())
    ((p,c) : more) => ((p,Space c) : Places more)
Need (_, a, kids) => (a,Limits kids)
Limits
    () => ()
    (()) => (())
    ((_,c) : more) => (Need c : Limits more)
Recover ((w,kids),(a,limits)) => (w,a,Merge(kids,limits))
Merge
    ((),()) => ()
    ((()),(())) => (())
    (((p,c) : more),(a : rest)) => ((p,Recover(c,a)) : Merge(more,rest))
Rebuild c => Recover (Space c,Need c)
"""

# Core takes site, descriptor and content explicitly. Changing just one
# nested requirement leaves the partition intact, but changes full equality.
core = factor + """
Again (site,c,body) => (site,Rebuild c,body)
Reduced (site,c,body) => (site,Space c,body)
Equal ($c,$c) => 1
Equal (_,_) => 0
Same ((p,a,b),(q,c,d)) => SameCuts (a,c)
SameCuts
    ((#w,((#p,(#n,())))),(#w,((#p,(#n,()))))) => 1
    (_,_) => 0
"""
strong = '((10,0),(8,1,((0,(8,8,())))),(........))'
weak = strong.replace('(8,8,())', '(8,1,())')
tail = weak.replace('(8,1,((0,', '(16,1,((0,')
inspect([(f'Equal(Again {strong},{strong})', 1),
         (f'Equal(Again {strong},{weak})', 0),
         (f'Same(Reduced {strong},Reduced {weak})', 1),
         (f'Same(Reduced {weak},Reduced {tail})', 0)], core, target('interpret'))

helpers = Path('../source/Library/ProjectFields.vt').read_text()
words = [3, 0x0803, 0xabab03, 0xffffff] + [3 | (1 << i) for i in range(8, 24)]
views = [
    ('5', ['- 11 5 0'], '((0,(3,1,_)),(8,(8,1,_)))'),
    ('_[5]', ['_ 11 5 1'], '((0,(3,1,_)),(3,(5,1,(_,_,_,_,_))),(8,(8,1,_)))'),
    ('[5]', ['_ 11 5 1', '- 11 5 0'], '((0,(3,1,_)),(3,(5,1,(()))),(8,(8,1,_)))'),
]
for hole, middle, children in views:
    head = f'Read s[24] :: [n[8], data[16] :: [lo[3], {hole}, hi[8]]] => '
    assert table(head + 'hi') == [
        's 0 24 8', 'n 0 8 8', 'data 8 16 8', 'lo 8 3 8', *middle, 'hi 16 8 8']
    constant(head + 'Offset hi\n' + helpers, 16)
    constant(head + 'Probe data\nProbe $c => Check Rebuild c\n'
             + f'Check (16,1,{children}) => *\nCheck _ => .\n' + factor, 1)
    constant(head + 'Size Form data\n' + helpers, 16 if hole == '_[5]' else 11)
    run_case(head + 'Form data\n' + helpers, words, writes=lambda _: [],
             result=lambda x: x >> 8 if hole == '_[5]' else ((x >> 8) & 7) | (x >> 16 << 3))
    run_case(head + 'First data\nFirst [left[8], right[8]] => left', words,
             result=lambda x: (x >> 8) & 255, writes=lambda _: [])
    run_case(head + 's{lo => (***)}', words, edit=lambda x: x | 0x700, writes=lambda _: [(1, 1)])
    # Concatenation compacts to eleven bits and discards the gap's origin.
    constant(head + 'Probe (lo,hi)\nProbe @_ => .\nProbe $(11,_,((0,_),(3,_))) => *', 1)
print('PASS three middle regions, descriptor reconstruction, physical recuts and local stores')

# Reuse Data through separate calls so that its two copies of a and b
# are local to separate rules. Both views honor the nested requirement.
record = 'Data :: [a[8], b[32 32]]\nRead s[128 32] :: [u[64],v[64]] => '
data = '\nView r :: Data => r\n'
weak = '\nWeak r[64] :: [a[8], b[32 1]@32] => r\n'
constant(record + 'SameCell (View u,View v)' + data + helpers, 1)
constant(record + 'SameCell (View u,Weak u)' + data + weak + helpers, 0)
constant(record + 'SameSite (View u,Weak u)' + data + weak + helpers, 1)
for name, pos in [('u', 32), ('v', 96)]:
    constant(record + f'At {name}\nAt r :: Data => Offset b\n' + helpers, pos)
    constant(record + f'At {name}\nAt r :: Data => Alignment b\n' + helpers, 32)

# Optional alignment can yield to the parent. A hard constraint cannot.
for width, pos, guarantee in [(16, 8, 8), (11, 3, 1)]:
    decl = f'Read s[{width}] :: [a[3], b[8]] => '
    assert table(decl + 'b')[-1] == f'b {pos} 8 {guarantee}'
    constant(decl + 'Alignment b\n' + helpers, 1)
for bad in ['Read s[16] :: [a[3], b[8 8]@3] => b', 'Read s[11] :: [a[3], b[8 8]] => b']:
    execute(target('map'), bad.encode(), reject=True)
    code(bad, deny=True)

for width in (8, 16):
    head = f'Read s[{width}] :: [a[3], {width-3}] => '
    constant(head + 'Size Form s\n' + helpers, 3)
    constant(head + 'Size s\n' + helpers, width)
    run_case(head + 's{a => (***)}', words, edit=lambda x: x | 7, writes=lambda _: [(0, 1)])
print('PASS alignment at two nested occurrences, preferred vs required cuts and trailing gaps')

# A row can have many siblings or a deep left subtree. In either case
# all descendants contribute once, even when the last child is a Bit.
for n in [4, 32]:
    linear = '(' + ','.join(['Bit'] * n) + ')'
    deep = 'Bit'
    for _ in range(n - 1):
        deep = '(' + deep + ',Bit)'
    for tree in [linear, deep, deep.replace(',Bit)', ' : Bit)')]:
        constant(f'Bit :: .\nBit :: *\nUnit :: {tree}\nRead s :: Unit => Width s\n'
                 'Width $(n,_,_) => i32 n\n', n)

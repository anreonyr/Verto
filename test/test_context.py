"""One library consumes explicit Core terms and the results of layout projections."""
from itertools import permutations
import sys

from support import ROOT, target
from compare_core import inspect

sys.path.append(str(ROOT / 'source/Language/Layout/test'))
from check_cpu import run_case

rules = (ROOT / 'test/examples/Context.vt').read_text()
adapter = (ROOT / 'source/Language/Layout/source/Library/ProjectFields.vt').read_text() + '\nSite _ => ()\n'
cases = []


def check(entry, rule, projected, explicit, want):
    cases.append((f'{rule} {explicit}', want))
    src = f'{entry} => i32 {rule} {projected}\n' + adapter + rules
    run_case(src, range(256), result=lambda _: want, writes=lambda _: [])


def flat(n, align=1):
    bits = ','.join(f'({i},(1,1,()))' for i in range(n))
    return f'({n},{align},({bits}))'


# Core uses 7 for the opaque base and () when the interval is absent.
nine = 'F s[16] :: [a,x[9]@3,b]'
check(nine, 'OffsetOf', 'Site x', '(7,3)', 3)
check(nine, 'WidthOf', 'Cell x', flat(9), 9)
check(nine, 'SameOrigin', '(Site s,Site a)', '((7,0),(7,0))', 1)
check(nine, 'SameWidth', '(Cell s,Cell a)',
      f'((16,1,((0,{flat(3)}),(3,{flat(9)}),(12,{flat(4)}))),{flat(3)})', 0)
check(nine, 'SameOrigin', '(Site Form x,Site x)', '((),(7,3))', 0)
check(nine, 'SameOrigin', '(Site (a,b),Site a)', '((),(7,0))', 0)

# Equal spans and top-level offsets, but x's first bit is itself a group.
pair = 'F s[8] :: [x[2] :: [a[1] :: [b[1]],c[1]], y[2]]'
nested = '(2,1,((0,(1,1,((0,(1,1,()))))),(1,(1,1,()))))'
check(pair, 'SameWidth', '(Cell x,Cell y)', f'({nested},{flat(2)})', 1)
check(pair, 'FirstLeaf', 'Cell x', nested, 0)
check(pair, 'FirstLeaf', 'Cell y', flat(2), 1)
check(pair, 'SameOrigin', '(Site x,Site y)', '((7,0),(7,2))', 0)
check(pair, 'SameOrigin', '(Site (x,y),Site x)', '((7,0),(7,0))', 1)
check(pair, 'SameOrigin', '(Site (*...),Site x)', '((),(7,0))', 0)
check('F s[8] :: [x[4 8]]', 'AlignmentOf', 'Cell x', flat(4, 8), 8)

for hole, payload, off in [('5', 11, 8), ('_[5]', 16, 3)]:
    entry = f'F s[16] :: [a[3],{hole},b[8]]'
    middle = '' if hole == '5' else f'(3,{flat(5)}),'
    cell = f'(16,1,((0,{flat(3)}),{middle}(8,{flat(8)})))'
    check(entry, 'WidthOf', 'Cell s', cell, 16)
    check(entry, 'SecondOffset', 'Cell s', cell, off)
    check(entry, 'WidthOf', 'Cell Form s', flat(payload), payload)

values = ['(..)', '(*.)', '(.*)', '(**)']
for x in values:
    for y in values:
        cases.append((f'SameContent({x},{y})', int(x == y)))
run_case(pair + ' => i32 SameContent(x,y)\n' + rules, range(256),
         result=lambda i: (i & 3) == ((i >> 2) & 3), writes=lambda _: [])

for order in permutations(['((*.),(..))', '(*...)', 'x']):
    expr = 'Split(' + ','.join(order) + ')'
    for i in range(16):
        value = '(' + ''.join('.*'[(i >> j) & 1] for j in range(4)) + ')'
        cases.append((expr.replace('x', value), 4 if i == 1 else 0))
    run_case('F s[8] :: [x[4]] => i32 ' + expr + '\n' + rules, range(256),
             result=lambda i: 4 if i & 15 == 1 else 0, writes=lambda _: [])

print('PASS', inspect(cases, rules, target('interpret')),
      'common Site, Cell and Form checks in Core, native and Layout')

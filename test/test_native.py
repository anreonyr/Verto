"""Compare the Core and Layout readers using identical rules."""
from pathlib import Path
import tempfile
from support import execute, target


def core(source, fail=False):
    return execute(target('core'), ('\n'+source+'\n').encode(), reject=fail)


def layout(source, fail=False):
    return execute(target('mixed'), (source+'\n').encode(), reject=fail)


start = 'F s[8] :: [a[4],b[4]] => '
for pattern in ['(a b)', '(a : b : c)', '(a :: b c)', '(#a #a)', 'a = (x,y)', '(a,,b)', '(a,)']:
    core('Main '+pattern+' => ()', True)
    layout(start+'a\nUnused '+pattern+' => .', True)
for expr in ['s{a := b}', 's{a => b,a => a}', 's{a => b,}', 's{a}', 's{b => }']:
    core('Main s :: (a,b) => '+expr, True)
    layout(start+expr, True)
print('PASS both readers reject ambiguous partitions, legacy forms and malformed edits')

with tempfile.TemporaryDirectory() as d:
    exe = Path(d) / 'test.elf'
    # A grouping is a pattern boundary. It cannot change the Form of a capture.
    exe.write_bytes(core('Main () => Eq (((*.),(..)),(*...))\nEq (#v,#v) => (89)\nEq (_,_) => (78)'))
    assert execute(exe, b'') == b'Y'
    assert layout(start+'Eq (((*.),(..)),(*...))\nEq (#v,#v) => *\nEq (_,_) => .') == layout(start+'*')
    exe.write_bytes(core('Main () => Check "3.33333"\nCheck (a,b,c,d,e,f,g) => (55)'))
    assert execute(exe, b'') == b'7'
print('PASS common Form in both entries, 7 ASCII bytes')

# Use the very same clauses in each entry. Only adapt the output convention.
from itertools import permutations
shared = """
Agree
    (#v,#v,#v) => *
    (_,_,_) => .
CutFour
    (#v,#v,#v) => Four v
    (_,_,_) => .
AtMiddle
    (#v,a :: #v,#v) => Four a
    (_,_,_) => .
Four
    (a,b,c,d) => *
    _ => .
Project #v => v
Leaf
    * => *
    _ => .
"""
terms = ['(*...)', '((*.),(..))', '((*.),.,.)']
checks = []
for a,b,c in permutations(terms):
    checks += [(f'Agree({a},{b},{c})',True), (f'CutFour({a},{b},{c})',True),
               (f'AtMiddle({a},{b},{c})',b==terms[0])]
for args in permutations([terms[0],terms[1],'(.*..)']):
    checks.append(('Agree('+','.join(args)+')',False))
checks += [('Agree((),(()),((),()))', True),('Agree(*,(*),((*,())))',True),
           ('Agree(19,(19),((19)))',True),('Agree(19,(1,9),19)',False),
           ('Agree(*,1,*)',False),('Agree("A",(*.....*.),(( *.....*. )))',True),
           ('Leaf (*)',False), ('Leaf Project (*)',True),
           ('Four ((*.),(..))',False),('Four Project ((*.),(..))',True)]
with tempfile.TemporaryDirectory() as d:
    exe = Path(d) / 'common.elf'
    exe.write_bytes(core('Main () => ('+','.join('ToByte '+x for x,_ in checks)
                         +')\nToByte * => 89\nToByte . => 78\n'+shared))
    verdicts = execute(exe, b'')
    assert len(verdicts) == len(checks)
    signals = [layout('F x[8] => '+bit) for bit in '.*']
    assert signals[0] != signals[1]
    for (expr,want),verdict in zip(checks,verdicts):
        assert verdict == (89 if want else 78), (expr,verdict,want)
        assert layout('F x[8] => '+expr+'\n'+shared) == signals[want], (expr,want)
print('PASS identical clauses in both entries,',len(checks),'cross-entry Form and boundary checks')

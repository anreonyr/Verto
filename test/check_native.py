"""Audit source notation, generated program text and both native readers."""
from pathlib import Path
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
build = root / 'build'
assert __debug__, 'Run the tests with assertions enabled'
files = sorted(p for p in root.rglob('*.vt') if p.relative_to(root).parts[0] != 'build')
from transcript import inputs
library = inputs(build / 'mixed.src')['mixed/Layout/Library.vt']
catalog = inputs(build / 'audit.src')['audit/Choice/Catalog.vt']
sources = [(p,p.read_bytes()) for p in files] + [('Library.vt',library),('Catalog.vt',catalog)]
for p, data in sources:
    for i, row in enumerate(data.decode().splitlines(), 1):
        # Delimiters in quoted ASCII and comments belong to the source text.
        text = re.sub(r'"[^"]*"', '', row).partition('//')[0]
        code = text.replace('::', '').replace('=>', '').replace('<=', '')
        assert not re.search(r'[=:]|@\(|\w@\d', code), (p, i, row)
assert not list(root.rglob('*.vs'))
assert not (root / 'syntax').exists()
makefile = (root / 'Makefile').read_text()
assert not any(name in makefile for name in ['surface.elf', 'Surface.vt', 'bridge.elf'])
print('PASS source audit,', len(sources), 'Verto modules, examples and generated sources')

def run(exe, data, fail=False):
    p = subprocess.run([build / 'run', build / exe], input=data, capture_output=True, timeout=30)
    assert p.returncode == int(fail) and (not fail or not p.stdout), (exe, data[:120], p.stderr)
    return p.stdout

body = (root / 'source/Layout/Binary32.vt').read_bytes()
wrapper = b"Library (102,51,50) ('P,arg,()) => Box f32(Unbox(arg))\n"
assert body.startswith(b'f32 ') and b'"0123456789"' in body
assert library == wrapper + body
assert run('link.elf', body) == wrapper + body
assert catalog == b'Catalog () => (Plus,Sub)\n'
print('PASS verbatim library body, native export clause, native operation catalog')

def core(source, fail=False):
    return run('core.elf', ('\n'+source+'\n').encode(), fail)

def layout(source, fail=False):
    return run('mixed.elf', (source+'\n').encode(), fail)

start = 'F s[8] :: [a[4],b[4]] => '
for pattern in ['(a b)', '(a : b)', '(a :: b c)', '(#a #a)', 'a = (x,y)', '(a,,b)', '(a,)']:
    core('Main '+pattern+' => ()', True)
    layout(start+'a\nUnused '+pattern+' => .', True)
for expr in ['s{a := b}', 's{a => b,a => a}', 's{a => b,}', 's{a}', 's{b => }']:
    core('Main s :: (a,b) => '+expr, True)
    layout(start+expr, True)
print('PASS both readers reject ambiguous partitions, legacy forms and malformed edits')

with tempfile.TemporaryDirectory() as d:
    exe = Path(d) / 'test.elf'
    # A grouping is a pattern boundary. It cannot change the Form of a capture.
    exe.write_bytes(core('Main () => Eq ((*.),(..)) (*...)\nEq #v #v => (89)\nEq _ _ => (78)'))
    assert run(exe, b'') == b'Y'
    assert layout(start+'Eq ((*.),(..)) (*...)\nEq #v #v => *\nEq _ _ => .') == layout(start+'*')
    exe.write_bytes(core('Main () => Check "3.33333"\nCheck (a,b,c,d,e,f,g) => (55)'))
    assert run(exe, b'') == b'7'
print('PASS common Form in both entries, 7 ASCII bytes')

# Use the very same clauses in each entry. Only adapt the output convention.
from itertools import permutations
shared = """
Agree
    #v #v #v => *
    _ _ _ => .
CutFour
    #v #v #v => Four v
    _ _ _ => .
AtMiddle
    #v a :: #v #v => Four a
    _ _ _ => .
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
           ('Leaf(( * ))',False), ('Leaf(Project((*)))',True),
           ('Four(((*.),(..)))',False),('Four(Project(((*.),(..))))',True)]
with tempfile.TemporaryDirectory() as d:
    exe = Path(d) / 'common.elf'
    exe.write_bytes(core('Main () => ('+','.join('ToByte('+x+')' for x,_ in checks)
                         +')\nToByte * => 89\nToByte . => 78\n'+shared))
    verdicts = run(exe, b'')
    assert len(verdicts) == len(checks)
    signals = [layout('F x[8] => '+bit) for bit in '.*']
    assert signals[0] != signals[1]
    for (expr,want),verdict in zip(checks,verdicts):
        assert verdict == (89 if want else 78), (expr,verdict,want)
        assert layout('F x[8] => '+expr+'\n'+shared) == signals[want], (expr,want)
print('PASS identical clauses in both entries,',len(checks),'cross-entry Form and boundary checks')

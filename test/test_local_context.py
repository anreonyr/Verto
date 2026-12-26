"""Older neighbours are visible in order but each is consumed by its own rule."""
from pathlib import Path
from tempfile import TemporaryDirectory

from support import ROOT, execute, target


# A, B and C each prepend their own name as data. The outer checks fail if
# reading a context consumes, reorders or duplicates any of those steps.
# G observes up to three neighbours. An exact empty tail matters here.
probe = """Main () => (
    ABC Run (K(A),K(B),K(C),K(G) : K(0))
    BAC Run (K(B),K(A),K(C),K(G) : K(0))
    BC Run (K(B),K(C),K(G) : K(0))
    ABC Run (K(A),K(B),K(C),K(Relay) : K(0))
    Group Run (K(A),K(B),K(C) : P((K(G) : K(0)),()))
)
Run raw => Evaluate ((Rules(()),()),raw,())
ABC (?P,(?K,?A),(?P,(?K,?B),(?P,(?K,?C),(?K,n)))) => n
BAC (?P,(?K,?B),(?P,(?K,?A),(?P,(?K,?C),(?K,n)))) => n
BC (?P,(?K,?B),(?P,(?K,?C),(?K,n))) => n
Group (?P,(?K,?A),(?P,(?K,?B),(?P,(?K,?C),(?P,(?K,n),())))) => n
Rules (()) => (
    (P(P(K(G),P(K(C),P(K(B),()))),K(0)),K(2))
    (P(P(K(G),P(K(C),P(K(B),P(K(A),())))),K(0)),K(3))
    (P(P(K(G),P(K(C),P(K(A),P(K(B),())))),K(0)),K(4))
    (P(P(K(G),()),K(0)),K(1))
    (P(P(K(Relay),Anon),V(1)),(K(G) : V(1)))
    (P(P(K(A),Anon),V(1)),P(K(A),V(1)))
    (P(P(K(B),Anon),V(1)),P(K(B),V(1)))
    (P(P(K(C),Anon),V(1)),P(K(C),V(1)))
)
"""
units = ['Evaluator/source/' + name + '.vt'
         for name in ('Context', 'Match', 'Evaluate', 'Apply')]
units += ['Table/source/Lookup.vt', 'Exact/source/Compare.vt']
public = 'K V P C Label Anon Yes No Hash Hit Absent Matched Missing Compile Public A B G Relay'
program = '\n'.join([public, probe] + [(ROOT / 'source' / f).read_text() for f in units])
with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'neighbours.elf'
    image.write_bytes(execute(target('core'), program.encode()))
    result = execute(image)
    assert result == bytes([3, 4, 2, 1, 1]), result
print('PASS deep left context, order, exact cut, fresh rule and product scopes')

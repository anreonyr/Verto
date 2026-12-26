"""Probe the actual evaluator with patterns stricter than surface syntax."""
from evaluator import probe_context


# Supply a stricter pattern directly to the real evaluator. No new source
# syntax is required. The G rule observes F but consumes G only. F must
# subsequently turn 3 into 8. H does not satisfy the extra constraint.
single = """Main () => (ProbeWith F,ProbeWith H)
ProbeWith outer => Byte Evaluate((Rules(()),()),(K(outer),K(G) : K(1)),())
Byte (?K,x) => x
Rules (()) => (
    (P(P(K(G),P(K(F),Anon)),K(1)),K(3))
    (P(P(K(G),Anon),Anon),K(2))
    (P(P(K(F),Anon),K(3)),K(8))
    (P(P(K(H),Anon),V(1)),V(1))
)
"""
probe_context(single, 'F H G', [8, 2])

# A, B and C each prepend their own name as data. The outer checks fail if
# reading a context consumes, reorders or duplicates any of those steps.
# G observes up to three neighbours. An exact empty tail matters here.
deep = """Main () => (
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
probe_context(deep, 'A B G Relay', [3, 4, 2, 1, 1])
print('PASS left context, non-consuming reads, order, exact cut, fresh rule and product scopes')

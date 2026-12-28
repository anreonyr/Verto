"""Probe the actual evaluator with patterns stricter than surface syntax."""
from evaluator import probe_context, probe_context_cases


# Supply a stricter pattern directly to the real evaluator. No new source
# syntax is required. The G rule observes F but consumes G only. F must
# subsequently turn 3 into 8. H does not satisfy the extra constraint.
single = """Main ~ => (ProbeWith F,ProbeWith H)
ProbeWith outer => Byte Evaluate((Rules(~),~),(K(outer),K(G) : K(1)),~)
Byte (?K,x) => x
Rules (~) => (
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
deep = """Main ~ => (
    ABC Run (K(A),K(B),K(C),K(G) : K(0))
    BAC Run (K(B),K(A),K(C),K(G) : K(0))
    BC Run (K(B),K(C),K(G) : K(0))
    ABC Run (K(A),K(B),K(C),K(Relay) : K(0))
    Group Run (K(A),K(B),K(C) : P((K(G) : K(0)),~))
)
Run raw => Evaluate ((Rules(~),~),raw,~)
ABC (?P,(?K,?A),(?P,(?K,?B),(?P,(?K,?C),(?K,n)))) => n
BAC (?P,(?K,?B),(?P,(?K,?A),(?P,(?K,?C),(?K,n)))) => n
BC (?P,(?K,?B),(?P,(?K,?C),(?K,n))) => n
Group (?P,(?K,?A),(?P,(?K,?B),(?P,(?K,?C),(?P,(?K,n),~)))) => n
Rules (~) => (
    (P(P(K(G),P(K(C),P(K(B),~))),K(0)),K(2))
    (P(P(K(G),P(K(C),P(K(B),P(K(A),~)))),K(0)),K(3))
    (P(P(K(G),P(K(C),P(K(A),P(K(B),~)))),K(0)),K(4))
    (P(P(K(G),~),K(0)),K(1))
    (P(P(K(Relay),Anon),V(1)),(K(G) : V(1)))
    (P(P(K(A),Anon),V(1)),P(K(A),V(1)))
    (P(P(K(B),Anon),V(1)),P(K(B),V(1)))
    (P(P(K(C),Anon),V(1)),P(K(C),V(1)))
)
"""
probe_context(deep, 'A B G Relay', [3, 4, 2, 1, 1])
print('PASS left context, non-consuming reads, order, exact cut, fresh rule and product scopes')


# Plain heads need no left constraint. The same argument reaches Choose
# under both outer calls, then the appropriate outer call still executes.
ordinary = """Main ~ => (Call F,Call H)
Call outer => Byte Execute(Rows(outer),Entry,~)
Rows (outer) => (
    (P(K(Entry),~),(K(outer),K(Choose) : K(1)))
    (P(K(Choose),K(1)),K(3))
    (P(K(F),K(3)),K(65))
    (P(K(H),K(3)),K(66))
)
Byte (?K,n) => n
"""
probe_context(ordinary, 'Entry F H Choose', [65, 66])

# Choose can reject H before reading Bad. Under F it must read Bad.
# A missing name constructs data, while a known name with the wrong
# caller fails. A captured caller can be compared with the argument.
boundaries = """Main (0) => (Call (H,Choose,Bad))
Main (1) => (Call (F,Choose,Bad))
Main (2) => (Call (View,Unknown,Good))
Main (3) => (Call (View,Only,Good))
Main (4) => (Call (F,Only,Good))
Main (5) => (Call (F,Owner,Good))
Main (6) => (Call (H,Owner,Good))
Main (7) => (Call (H,Committed,Good))
Call (outer,inner,arg) => Byte Evaluate((Rules(~),~),(K(outer),K(inner),K(arg) : K(0)),~)
Byte (?K,n) => n
Rules (~) => (
    (P(P(K(Choose),P(K(F),~)),K(9)),K(90))
    (P(P(K(Choose),Anon),Anon),K(65))
    (P(P(K(Only),P(K(F),~)),K(F)),K(66))
    (P(P(K(Owner),P(V(1),~)),V(1)),K(67))
    (P(P(K(Owner),Anon),Anon),K(68))
    (P(P(K(Committed),P(K(H),~)),Anon),(K(Bad) : K(0)))
    (P(P(K(Committed),Anon),Anon),K(90))
    (P(P(K(Bad),Anon),K(1)),K(90))
    (P(P(K(Good),Anon),K(0)),K(F))
    (P(P(K(View),Anon),P(K(Unknown),K(F))),K(69))
    (P(P(K(View),Anon),Anon),K(90))
    (P(P(K(F),Anon),V(1)),V(1))
    (P(P(K(H),Anon),V(1)),V(1))
)
"""
probe_context_cases(boundaries, 'F H Choose Only Bad Good Unknown View Owner Committed', [
    (b'\x00', b'A'),   # H skips the failed argument.
    (b'\x01', None),   # F demands it, so no later clause can apply.
    (b'\x02', b'E'),   # Unknown constructs ordinary data.
    (b'\x03', None),   # Only exists but rejects View.
    (b'\x04', b'B'),   # Only accepts F.
    (b'\x05', b'C'),   # The caller matches the returned F.
    (b'\x06', b'D'),   # H differs from F, so the next rule applies.
    (b'\x07', None),   # A chosen body fails without retrying.
])
print('PASS ordinary calls, demand, missing names, captured neighbours and failed bodies')

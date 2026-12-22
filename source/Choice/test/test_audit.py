"""Check the graph emitted by the Verto rules against independent word search."""
from test_search import I, OPS, REV, MODES, decode, apply, execute, compile_input
from collections import Counter
from io import BytesIO
from notation import check_notation
from support import target
from transcript import inputs

def follow(m,ops):
    for p in ops:
        m=apply(m,p)
    return m

def direct(start,ops,limit,allowed=None):
    seen={start:0}
    level={start}
    for depth in range(1,limit+1):
        level={apply(x,p) for x in level for p in ops} - seen.keys()
        if allowed is not None:
            level &= allowed
        seen.update((x,depth) for x in level)
    return seen

def audit(data,selector):
    raw=[op for op in OPS if selector=='both' or op[0]==selector]
    rev={p for p in raw if any(follow(I,[p,q])==follow(I,[q,p])==I for q in raw)}
    gen={apply(I,p) for p in rev}
    ball=direct(I,rev,2)
    if selector=='both':
        assert set(ball)==MODES
    buf=BytesIO(data)
    def number(): return buf.read(1)[0]
    def words(n):
        x=buf.read(4*n)
        assert len(x)==4*n
        return decode(x)
    counts=tuple(buf.read(4))
    assert counts==(len(raw),len(rev),len(gen),len(ball)),counts
    print('PASS',selector,'encodings / witnesses / generators / nodes',counts)
    ops=set()
    for _ in rev:
        p,q=words(2)
        assert p in rev and q in rev
        assert follow(I,[p,q])==follow(I,[q,p])==I
        from test_search import llvm
        for order in ([p,q],[q,p]):
            assert execute([],llvm(order))==6
        ops.add(p)
    assert ops==rev
    nodes=[]
    for _ in ball:
        code=words(number())
        m=follow(I,code)
        assert set(code)<=rev and len(code)==ball[m]
        nodes.append(m)
    assert set(nodes)==set(ball)
    graph={m:[] for m in nodes}
    for dest in nodes:
        for _ in range(number()):
            src=nodes[number()]
            code=words(number())
            assert len(code) in (1,2) and set(code)<=rev
            assert follow(src,code)==dest
            graph[src].append((dest,len(code)))
    assert not buf.read()
    saved=Counter()
    for src in nodes:
        full=direct(src,rev,4)
        restricted=direct(src,rev,4,set(ball))
        best={src:0}
        for _ in range(4):
            old=dict(best)
            for u,n in old.items():
                for v,k in graph[u]:
                    best[v]=min(best.get(v,999),n+k)
        for dst in nodes:
            assert best[dst]==full[dst]
            if restricted[dst]>best[dst]:
                saved[(restricted[dst],best[dst])]+=1
    print('PASS',len(nodes)**2,'ordered switches vs all instruction strings up to four steps')
    if selector=='both':
        assert saved=={(4,2):128}
        print('PASS',saved[(4,2)],'shorter transitions through temporary states')
        assert apply(I,('add',5,5,5)) not in ball
        assert ('add',5,5,5) not in rev and ('sub',6,5,6) in rev
        print('PASS self inverse SUB retained, doubling ADD excluded')
    # Two basis samples do not prove additivity for an arbitrary operation.
    def xor(a,b): return (a,a^b)
    assert xor(1,0)==(1,1) and xor(0,1)==(0,1)
    assert xor(1,1)!=(1,2)
    print('PASS nonlinear XOR counterexample')

if __name__ == '__main__':
    audit(compile_input('audit.elf', ''), 'both')
    files = inputs(target('audit').with_suffix('.src'))
    assert 'Compiler/Machine/Project.vt' not in files
    catalog = files['@/audit/Choice/Catalog.vt']
    check_notation('Catalog.vt', catalog)
    assert catalog == b'Catalog () => (Plus,Sub)\n'
    print('PASS generated native operation catalog')

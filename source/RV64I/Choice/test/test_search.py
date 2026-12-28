"""Independent shortest paths over raw ADD/SUB edits and source intervals."""
from heapq import heappop, heappush
import sys
from pathlib import Path

from instructions import (I, MODES, OLD, OPS, REV, TRANSIENT, apply, compile_input,
                          decode, execute)

def literal(x):
    return str(x) if x >= 0 else f'Neg({-x})'

def source(steps):
    return ''.join(f'S{i} r :: (x5,x6) => r{{x5 => Add (x5,{literal(k)}), '
                   f'x6 => Add (x6,{literal(l)})}}\n' for i,(k,l) in enumerate(steps))

def affine(m,a,b):
    return tuple((x,y,x*a+y*b) for x,y in m)

def body(m,a,b):
    for d,(_,_,k) in enumerate(affine(m,a,b),5):
        while k:
            n = max(-2048,min(2047,k))
            yield ('addi',d,d,n)
            k -= n

def shortest(steps,fuse,modes,ops=None):
    # Vertices are (source prefix, representation). An edge takes ONE
    # instruction to change representation or consumes a nonempty interval.
    # When ops is supplied require an exact witness for this optimal stream.
    prefix = [(0,0)]
    for a,b in steps:
        x,y = prefix[-1]
        prefix.append((x+a,y+b))
    if ops is not None:
        states = [affine(I,0,0)]
        for op in ops:
            states.append(apply(states[-1],op))
        assert states[-1]==affine(I,*prefix[-1])
    # At most four instructions via identity. A strictly shorter switch has
    # at most three, so every intermediate node is one edge from a boundary.
    transit = TRANSIENT if modes == MODES else modes
    def edges(i,m):
        for op in REV:
            n = apply(m,op)
            if n in transit:
                yield i,n,[op]
        if m not in modes:
            return
        a,b = prefix[i]
        for j in range(i+1,len(prefix)):
            x,y = prefix[j]
            yield j,m,list(body(m,x-a,y-b))
            if not fuse:
                break
    queue = [(0,0,I)]
    seen = set()
    while queue:
        cost,i,m = heappop(queue)
        if (i,m) in seen:
            continue
        seen.add((i,m))
        if ops is not None:
            assert states[cost]==affine(m,*prefix[i])
        if i==len(steps) and m==I:
            return cost
        for j,n,code in edges(i,m):
            end = cost + len(code)
            if ops is None or ops[cost:end]==code:
                heappush(queue,(end,j,n))
    raise AssertionError((steps,fuse,ops))

CASES = {
    'Addi': [(8,0)],
    'Depth': [(682,2046)]*7,
    'Alternate': [(2,1),(1,1),(2,1),(1,1),(2,1)],
    'Ordered': [(2,1),(1,1),(2,1),(2047,-1),(2,1),(1,1),(2,1)],
    'Cancel': [(0,0),(2047,-2047),(-2047,2047)],
    'Three': [(2047,2047)]*3,
    'Opposite': [(2047,-2047)]*3,
    'Split': [(2047,2047)]*3+[(1,0)]*3,
    'Small': [(8,8)]*5,
    'Twice': [(1023,2046)]*5,
    'Mixed': [(2047,2047)]*3+[(1023,2046)]*5,
    'Mirror': [(2046,1023)]*5,
    'Negative': [(-2048,1024)]*5,
    'Reflect': [(2047,2047)]*2+[(-1,2047)]+[(2047,2047)]*2,
    'Compose': [(2047,2047)]*3+[(1,2047)]*3,
}

def swaps():
    # Independent graph in logical coordinates. A swap exchanges the rows
    # of the input expression. A free transition must preserve both
    # physical registers including the constant column.
    def flip(m):
        return tuple((y,x) for x,y in m)
    def oracle(steps, fuse, stream=None):
        states = [affine(I,0,0)]
        for op in stream or []:
            states.append(apply(states[-1],op))
        logical = [states[0]]
        for step in steps:
            rows = logical[-1]
            logical.append(rows[::-1] if step is None else
                           tuple((x,y,z+k) for (x,y,z),k in zip(rows,step)))
        def physical(i,m):
            (a,b,c),(d,e,f) = logical[i]
            return tuple((p*a+q*d,p*b+q*e,p*c+q*f) for p,q in m)
        def edges(i,m):
            odd = logical[i][0][0] == 0
            for op in REV:
                n = apply(m,op)
                if (flip(n) if odd else n) in TRANSIENT or (i==len(steps) and n==I):
                    yield i,n,[op]
            if (flip(m) if odd else m) not in MODES:
                return
            n = m
            for j in range(i+1,len(steps)+1):
                if steps[j-1] is None:
                    n = flip(n)
                old, new = physical(i,m), physical(j,n)
                assert [r[:2] for r in old] == [r[:2] for r in new]
                delta = [y[2]-x[2] for x,y in zip(old,new)]
                yield j,n,list(body(I,*delta))
                if not fuse:
                    break
        todo, seen = [(0,0,I)], set()
        while todo:
            cost,i,m = heappop(todo)
            if (i,m) in seen:
                continue
            seen.add((i,m))
            if stream is not None:
                assert states[cost] == physical(i,m)
            if i==len(steps) and m==I:
                return cost
            for j,n,ops in edges(i,m):
                if stream is None or stream[cost:cost+len(ops)] == ops:
                    heappush(todo,(cost+len(ops),j,n))
        raise AssertionError(steps)

    # From each of the 33 nodes the shortest exit to S ends with a
    # verified generator from another node. Check without a radius bound.
    distances = {I[::-1]:0}
    for depth in range(1,4):
        for m in list(distances):
            for op in REV:
                distances.setdefault(apply(m,op),depth)
    assert distances[I] == 3 and MODES <= distances.keys()
    for m in MODES:
        assert any(apply(m,op) in MODES | {I[::-1]} and
                   distances[apply(m,op)] == distances[m]-1 for op in REV)
    for steps in [[None], [None,None], [(3,0),None,(0,-3),None],
                  [None,(2047,-2048)], [(2,1),None,(1,1),None,(2,1),None]]:
        text = ''.join(f'S{i} (x5,x6) => (x6,x5)\n' if s is None else
                       source([s]).replace('S0 ',f'S{i} ') for i,s in enumerate(steps))
        for fuse,exe in [(False,'search'),(True,'final')]:
            blob = compile_input(exe,text)
            ops = decode(blob)
            assert len(ops) == oracle(steps,fuse) == oracle(steps,fuse,ops)
            execute(steps,blob)
            print('PASS swap',steps,exe,len(ops),blob.hex(' ',4))

def main():
    swaps()
    gen = {apply(I,p) for p in REV}
    assert (len(OPS),len(REV),len(gen),len(MODES))==(16,8,6,33)
    print('PASS 16 encodings, 8 reversible, 6 distinct generators, 33 representations')
    for fuse,exe in [(False,'search.elf'),(True,'final.elf')]:
        if len(sys.argv)>1 and sys.argv[1]!=exe:
            continue
        assert compile_input(exe, 'F r :: (x5,x6) => r') == b''
        assert compile_input(exe, 'F r :: (x5,x6) => r{x5 => Add(x5,8)}') == compile_input(exe, source([(8,0)]))
        for bad in ['F (x5,x6) => (x6,x6)', 'F (x5,x6) => (Add(x5,x6),x6)',
                    'F (x0,x6) => (Add(x0,8),x6)', 'F (x5,x6) => (Add(x5,2048),x6)',
                    'F (x5,x6) => (x5,Sub(x6,2049))','Addi x5 x6 8']:
            compile_input(exe,bad,True)
        print('PASS invalid inputs rejected')
        totals = [0,0,0]
        runs = 0
        print(exe,'identity / old five / all')
        assert set(CASES) == {p.stem for p in Path('examples').glob('*.vt')}
        for name,steps in CASES.items():
            blob = compile_input(exe,Path('examples',name+'.vt').read_text())
            ops = decode(blob)
            costs = [shortest(steps,fuse,modes) for modes in ({I},OLD,MODES)]
            best = costs[-1]
            assert len(ops)==best==shortest(steps,fuse,MODES,ops), (name,ops,costs)
            if (fuse and name=='Reflect') or (not fuse and name=='Ordered'):
                positive = {m for m in MODES if m[0][0]*m[1][1]-m[1][0]*m[0][1]==1}
                assert shortest(steps,fuse,positive)>best
            if (fuse and name=='Compose') or (not fuse and name in ('Ordered','Alternate')):
                powers = {I}|gen|{apply(apply(I,p),p) for p in REV}
                assert shortest(steps,fuse,powers)>best
            if name=='Alternate':
                assert costs == ([2,2,2] if fuse else [10,10,9])
                assert compile_input(exe,source(steps)) == blob
            runs += execute(steps,blob)
            totals = [x+y for x,y in zip(costs,totals)]
            print(name,*costs,blob.hex(' ',4),flush=True)
        print(f'PASS {len(CASES)} programs, shortest paths, LLVM bytes, exact affine identities')
        print(f'PASS {runs} RV64 executions, all registers and PC, including wraparound')
        print('PASS total instructions for identity, old five, all:',*totals)

if __name__ == '__main__':
    main()

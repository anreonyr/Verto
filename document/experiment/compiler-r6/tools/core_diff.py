"""Replay both verified Core blocks through RV64I. Wire format is prefix 0, 1 or A/B/C."""
import argparse
from collections import Counter
import itertools
import json
from pathlib import Path
import re
import subprocess
from common import ROOT, R5, SEED, RELEASE, SOURCE, FLAGS, GUEST, digest, require, record, run, compile_file

ORIGINAL = 'b9f940eb35a24c8d3fcfd479edda42654886f4e311c75db421f48c7b67a62666'
V2 = '467e6f2b4061411d3eaeef7e25398e61a9c69729b5078c8e12fcab8332ee1b83'
RULES = ['Step','Apply','Connect','Join','Settle','Next']


def blocks(source):
    old = json.loads((R5/'baseline/check/Inputs.json').read_bytes())['Rewrite.vt'].encode()
    current = (ROOT/'src/Core/Rewrite.vt').read_bytes().partition(b'\n')[2]
    require(len(old)==670 and digest(old)==ORIGINAL and digest(current)==V2,'changed Core')
    require(source.count(current)==1 and source.count(old)==0,'v2 Core count')
    for name in RULES:
        heads=re.findall(rb'^'+name.encode()+rb'(?=[\s\[])',source,re.M)
        require(len(heads)==1, 'duplicate definition',name)
    for path in ['baseline/Verto.vt','work/Bridge.vt','work/Verto.vt','tree/Verto.vt',
                 'bridge/Pages.vt','release/Verto.vt']:
        require((R5/path).read_bytes().count(old)==1,path)
    return old,current


# A separate mathematical model. None is Nil. A single result may itself be Nil.
def row(*items):
    tail=None
    for item in reversed(items):
        tail=(item,tail)
    return tail


def pair(x):
    return isinstance(x,tuple)


def single(x):
    return pair(x) and x[1] is None


def two(x):
    return pair(x) and single(x[1])


def join(a,b):
    if single(a) and single(b):
        return row((a[0],b[0]))


def connect(path,tree):
    if single(path):
        p=path[0]
        while p is not None:
            if not pair(p) or not pair(tree) or p[0] not in (None,row(None)):
                return None
            tree=tree[int(p[0] is not None)]
            p=p[1]
        return row(tree)
    if pair(path):
        return join(connect(path[0],tree),connect(path[1],tree))


def apply(x,y,w):
    if single(x) and single(y) and pair(w):
        return join(connect(x[0],w),connect(y[0],w[::-1]))


def step(w):
    if pair(w) and all(pair(side) and single(side[0]) for side in w):
        (p,x),(q,y)=w
        return apply(connect(q,x),connect(p,y),w)


def settle(w):
    for _ in range(64):
        result=step(w)
        if result is None:
            return w
        w=result[0]
    raise ValueError('test case failed to stop')


def reference(op,w):
    if op=='T': return settle(w)
    if op=='S': return step(w)
    if op=='A' and pair(w) and two(w[1]): return apply(w[0],w[1][0],w[1][1][0])
    if op=='J' and two(w): return join(w[0],w[1][0])
    if op=='C' and two(w): return connect(w[0],w[1][0])
    if op=='N':
        if two(w):
            if w[0] is None: return w[1][0]
            if single(w[0]): return settle(w[0][0])
        raise LookupError('malformed Next')
    return None


def wire(x):
    if x is None: return b'0'
    if pair(x): return b'1'+wire(x[0])+wire(x[1])
    return bytes([x])


def endpoint(payload):
    return (row(row(None)),(row(row(None,row(None),row(None))),payload))


def cases():
    a,b,c=65,66,67
    leaves=[None,a,b,row(None),row(a),(a,b),((a,b),c),(a,(b,c))]
    left=row(row(None))
    right=row(row(row(None)))
    paths=[None,a,row(None),row(a),left,right,row(row(None,row(None))),
           row(row(row(None),None)),(left,right),(right,left),((left,left),right),(row(None),a)]
    for key,w in itertools.product(paths,leaves):
        yield 'C',row(key,w)
    for u,v in itertools.product(leaves,leaves):
        yield 'J',row(u,v)
    for p,q in itertools.product([row(None),left,right,(left,right),a],repeat=2):
        for w in [(a,b),((a,b),c),None]:
            yield 'A',row(row(p),row(q),w)
    for w in leaves+[row(a,b,c),row(None,row(a),a),row(None,row(a)),row(row(b),a)]:
        for op in 'SACJTN':
            yield op,w
    for m in range(1,7):
        w=(a,b)
        for _ in range(m): w=tuple(map(endpoint,w))
        yield 'S',w
        yield 'T',w
        yield 'N',row(row(w),c)
        yield 'N',row(None,w)
    for p,q in itertools.product([None,row(None),row(row(None)),a],repeat=2):
        w=((row(p),(left,right)),(row(q),(right,left)))
        yield 'S',w
        yield 'T',w


def verify(compiler,source,out,vm=GUEST,seed=SEED):
    old,current=blocks(source)
    out.mkdir(exist_ok=True,parents=True)
    report=dict(legacy_block=digest(old),v2_block=digest(current),bytes=len(current),
                offset=source.index(current),compilations={},cases=[])
    images=[]
    for name,prefix,core,cc in [('R5',b'\n//%v1\n',old,seed),('R6',b'\n',current,compiler)]:
        code=prefix+core+b'\n'+(ROOT/f'tests/core/{name}.vt').read_bytes()
        (out/f'{name}.vt').write_bytes(code)
        images.append(out/f'{name}.elf')
        report['compilations'][name]=compile_file(cc,code,images[-1],vm=vm)
    def check(data,status,expected):
        results=[]
        for image in images:
            actual,stats=run(image,data,vm=vm,status=status,expect=expected)
            results.append(dict(result=actual.decode(),guest=stats))
        report['cases'].append(dict(input=data.decode(),status=status,expected=expected.decode(),actual=results))
    # A deliberate non-halting control is observed only to a finite prefix.
    # Budget exits must never be accepted as language failures.
    bounded=out/'observe-prefix'
    subprocess.run(['gcc',*FLAGS,'-DBUDGET=200000',ROOT/'tools/Guest.c','-o',bounded],check=True)
    report['unsettled_prefixes']=[]
    for op,w in cases():
        try:
            result=wire(reference(op,w))
        except ValueError:
            require(op=='T','unexpected unbounded example')
            data=b'T'+wire(w)
            results=[]
            for image in images:
                p=subprocess.run([bounded,image],input=data,capture_output=True,timeout=5)
                require(p.returncode==125 and not p.stdout and b'steps=200001 ' in p.stderr,
                        'early stop',data,p.stderr)
                results.append(dict(exit=p.returncode,trace=p.stderr.decode().strip()))
            report['unsettled_prefixes'].append(dict(input=data.decode(),actual=results))
        except LookupError:
            check(op.encode()+wire(w),1,b'')
        else:
            check(op.encode()+wire(w),0,result)
    check(b'L',0,b'1A0')
    check(b'F',1,b'')
    report['counts']=dict(Counter(item['input'][0] for item in report['cases']))
    record(out/'differential.json',report)
    print('PASS Core',len(report['cases']),'cases x 2',report['counts'])
    return report['counts']


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('out',type=Path)
    ap.add_argument('--compiler',type=Path,default=RELEASE)
    ap.add_argument('--source',type=Path,default=SOURCE)
    a=ap.parse_args()
    verify(a.compiler,a.source.read_bytes(),a.out)

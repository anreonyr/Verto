"""Test the emitted RV64I program with a structural encoding, including empty leaves."""
import itertools
import random
import sys
import tempfile
from pathlib import Path
from tree_reference import render
from structures import run

def preorder(t):
    if t is None: return b'N'
    if isinstance(t, str): return t.encode('ascii')
    return b'P'+preorder(t[0])+preorder(t[1])

def main():
    vm, compiler = [Path(i).resolve() for i in sys.argv[1:]]
    groups=[[None, 'a','b']]
    for i in range(1,6):
        groups.append([(l,r) for m in range(i) for l in groups[m] for r in groups[i-1-m]])
    rng=random.Random(51)
    inputs=list(itertools.chain(*groups[:4],rng.sample(groups[4],64),rng.sample(groups[5],64)))
    print('shape test, static inputs:',len(inputs),flush=True)
    batch=20
    with tempfile.TemporaryDirectory() as d:
        image=Path(d)/'check.elf'
        for j in range(0,len(inputs),batch):
            items=inputs[j:j+batch]
            data=None
            for x in reversed(items):
                data=x,data
            expr=render(data).replace("a","'a'").replace("b","'b'")
            source=f"""
Main _ => Encode [{expr}, ~]
Encode [~, tail] => ['N' : tail]
Encode [[l : r], tail] => ['P' : Encode [l, Encode [r, tail]]]
Encode [c, tail] => [c : tail]
"""
            status,code,marker=run(vm,compiler,source.encode('ascii'))
            if status:raise RuntimeError((j,marker,source))
            image.write_bytes(code)
            status,out,marker=run(vm,image,b'')
            if status or out!=preorder(data):raise RuntimeError((j,marker,source,preorder(data),out))
    print('PASS preorder and empty leaves. Exhaustive through 3 Pairs, plus 64 trees each at 4 and 5 Pairs.')
if __name__=='__main__':
    main()

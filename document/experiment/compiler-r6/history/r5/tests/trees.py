#!/usr/bin/env python3
"""Run varying arbitrary Site and Form trees through one compiled image."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import secrets
import subprocess
import tempfile
from machine import ROOT,check,compile_source


def encode(t):
    if t is None:
        return b'N'
    if type(t) is int:
        return b'A'+bytes([t])
    return b'P'+encode(t[0])+encode(t[1])


def leaves(t):
    if t is None:
        return b''
    if type(t) is int:
        return bytes([t])
    return leaves(t[0])+leaves(t[1])


def sample(rng,depth):
    if not depth or rng.randrange(10)<4:
        return rng.choice([None,0,255,65,80,78,rng.randrange(256)])
    return sample(rng,depth-1),sample(rng,depth-1)


def trials(rng,n):
    for s,t in [(None,(None,None)),(1,(None,1)),(((0,1),255),(0,(1,255))),
                ((None,65),(65,None)),(None,None),((0,255),(0,255))]:
        yield s,t,t,s
        yield s,s,t,t
    for left in [False,True]:
        t=None
        for j in range(256):
            t=(t,j) if left else (j,t)
        yield t,t,None,t
    def next_tree(t):
        k=rng.randrange(5)
        if k==0: return t
        if k==1: return t,None
        if k==2: return None,t
        return sample(rng,7)
    for _ in range(n):
        s=sample(rng,7)
        f=sample(rng,6)
        yield s,next_tree(s),f,next_tree(f)


def name_input(count):
    # Force real values on both sides of a non-octet identity page.
    names=', '.join(str(1024+j) for j in range(count))
    return f"""
Main [q] => Distinct [[{names}, Last q], ~]
Last 0 => 1024
Last 1 => 1280
Last _ => 777
Distinct [~, _] => ['Y']
Distinct [[x : more], seen] => Has [x, seen]
    'Y' => ['N']
    'N' => Distinct [more, [x : seen]]
Has [x, [x : _]] => 'Y'
Has [x, [_ : rest]] => Has [x, rest]
Has [_, ~] => 'N'
""".encode()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('guest',type=Path)
    ap.add_argument('compiler',type=Path)
    ap.add_argument('--seed',type=int)
    ap.add_argument('--rounds',type=int,default=1024)
    args=ap.parse_args()
    guest=args.guest.resolve()
    compiler=args.compiler.resolve()
    seed=args.seed if args.seed is not None else secrets.randbits(53)
    rng=random.Random(seed)
    print('seed',seed,flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        elf=Path(tmp)/'test.elf'
        def run(inp,want):
            p=subprocess.run([guest,elf],input=inp,capture_output=True,timeout=120)
            stats=json.loads(p.stderr)
            check(p.returncode==stats['status']==0 and p.stdout==want and stats['size']==len(want),
                  inp[:80],p.stdout[:80],want[:80],stats)
            return stats['steps']
        def build(src):
            code,stats=compile_source(guest,compiler,src)
            elf.write_bytes(code)
            print('compiled',stats['source_sha256'],stats['elf_sha256'])
        build((ROOT/'examples/CheckTrees.vt').read_bytes())
        digest=hashlib.sha256()
        total=0
        for i,(s,t,f,g) in enumerate(trials(rng,args.rounds)):
            inp=b''.join(map(encode,(s,t,f,g)))
            flags=[s==t,f==g,(s,f)==(t,g),leaves(s)==leaves(t),leaves(f)==leaves(g),True]
            want=bytes(89 if flag else 78 for flag in flags)+b''.join(map(encode,(s,f,s,g,t,f)))
            total+=run(inp,want)
            digest.update(inp)
        print('PASS',i+1,'four-tree inputs, exact reconstruction, copy, relocation and equality,',
              total,'instructions, input SHA256',digest.hexdigest())
        build(name_input(530))
        for inp,want in [(0,b'N'),(1,b'N'),(2,b'Y')]:
            run(bytes([inp]),want)
        print('PASS 530 non-byte Names, aliases across page boundaries, distinct control')


if __name__=='__main__':
    main()

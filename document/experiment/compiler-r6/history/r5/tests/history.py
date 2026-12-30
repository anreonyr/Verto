#!/usr/bin/env python3
"""Compile original v15 depth and sharing cases with both the seed and release.

Only the public compatibility marker is inserted in the release inputs.
Run the actual release images even when they match historical code exactly.
"""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
ORIGINAL=ROOT/'baseline'
GUEST,COMPILER=[Path(a).resolve() for a in sys.argv[1:]]
sequence=bytes([0,255,128,65,34,10,13,99,1,2,20,88,5])


def run(elf,data):
    p=subprocess.run([GUEST,elf],input=data,capture_output=True,timeout=180)
    stats=json.loads(p.stderr)
    if (p.returncode not in (0,1) or stats['status']!=p.returncode or stats['size']!=len(p.stdout)
            or (p.returncode and p.stdout)):
        raise ValueError((p.stderr[:150],p.stdout[:70]))
    return p.returncode,p.stdout,stats['marker']


def load(name):
    return json.loads((ORIGINAL/'check'/(name+'.json')).read_bytes())


def depth(name,sizes):
    for n in sizes:
        data=(sequence*(n//len(sequence)+1))[:n] if name=='History' else b'Q'*n
        h=b'BAAB' if n%2 else b'ABBA'
        want={'Forward':b'ABBA','Rotate':h,'Project':h+(b'BA' if n%2 else b'AB'),
              'Reject':None,'Ignore':b'OK','History':h+data[::-1],'Weave':b'ABBA',
              'FailingProjection':None,'Spine':data+b'AB','Retry':b'Y'}[name]
        yield data,want


def direct():
    for data in [b'0',b'1',b'12 3\n',b'\t 114514\r',str(2**64).encode(),
                 str(10**40+7).encode(),b'',b'1X',b'\t ']:
        s=b''.join(data.split())
        yield data, (bin(int(s))[2:]+'\n').encode() if s.isdigit() else None


def extra():
    for tag in range(12):
        for small in [b'',b'\0',b'\xff',bytes([1,0,2,128,255,10])]:
            yield bytes([tag])+small
    for tag,n in [(0,32769),(10,16385),(11,16385)]:
        yield bytes([tag])+bytes((i*73+(i>>8))&255 for i in range(n))


def main():
    sources=load('Inputs')
    checks=[(name,s,depth(name,sizes)) for name,s,sizes in load('Depth')]
    checks.append(('Numeral',sources['Verto-Functional-Direct.vt'],direct()))
    checks.append(('Extra',sources['Extra'],((x,None) for x in extra())))
    count=0
    with tempfile.TemporaryDirectory() as tmp:
        base,out=Path(tmp)/'v15.elf',Path(tmp)/'release.elf'
        for name,s,runs in checks:
            orig=s.encode('latin1')
            row,_,body=orig.partition(b'\n')
            v1=row+b'\n//%v1\n'+body
            first=run(ORIGINAL/'Verto.elf',orig)
            second=run(COMPILER,v1)
            if first!=second or first[0] or first[1][:4]!=b'\x7fELF':
                raise ValueError((name,'different ELF or status',[(x,len(y),z) for x,y,z in [first,second]]))
            base.write_bytes(first[1])
            out.write_bytes(second[1])
            size=0
            for inp,want in runs:
                ref=run(base,inp)
                got=run(out,inp)
                if got!=ref or (name!='Extra' and got[:2]!=(int(want is None), want or b'')):
                    raise ValueError((name,len(inp),got[0],got[1][:24],got[2]))
                count+=1
                size+=1
            print('PASS',name,'identical ELF, status, bytes and marker over',size,'inputs',flush=True)
    print('PASS',len(checks),'v15 images and',count,'differential executions')


if __name__=='__main__':
    main()

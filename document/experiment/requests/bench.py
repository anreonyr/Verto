"""Compare identical single-tree programs with independent expectations."""
from pathlib import Path
import sys,subprocess,json,re,hashlib,tempfile,itertools
before,after=[Path(p).resolve() for p in sys.argv[1:]]
def run(root,image,data):
    proc=subprocess.run([root/'build/run',image],input=data,capture_output=True,timeout=300)
    assert proc.returncode in (0,1),(image,proc.stderr[-500:])
    stats={k.decode():int(v) for k,v in re.findall(rb'(steps|heap|stack)=(\d+)',proc.stderr)}
    return proc.returncode,proc.stdout,stats
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
  rows=[]
  seq=[bytes(range(n)) for n in (0,1,2,4,16,64,256)]
  domain=[bytes(t) for n in range(5) for t in itertools.product([0,1,255],repeat=n)]
  def group(tag,program,inputs,want):
    for variant,src in [('old',program),('direct',program)]:
        src=src.strip()+'\n'
        root=before if variant=='old' else after
        status,blob,c=run(root,root/'build/core.elf',b'\n'+src.encode())
        assert not status,(tag,src,c)
        with tempfile.TemporaryDirectory() as d:
            image=Path(d)/'tiny.elf'
            image.write_bytes(blob)
            obs=[]
            for data in inputs:
                rc,value,stats=run(root,image,data)
                expected=want(data)
                assert (rc,value)==(int(expected is None),expected or b''),(tag,variant,data,value,rc,expected)
                obs.append(dict(input=data.hex(),output=value.hex(),rc=rc,**stats))
        rows.append(dict(case=tag,variant=variant,source=src,bytes=len(src.encode()),elf=len(blob),sha=sha(blob),compile=c,runs=obs))
        print(tag,variant,len(blob),obs[0]['steps'],obs[0]['heap'],obs[0]['stack'],file=sys.stderr,flush=True)
  group('identity','Main xs => xs',seq,lambda b:b)
  group('swap','Main (a,b) => (b,a)',[b'ab']+domain,lambda b:b[::-1] if len(b)==2 else None)
  group('write','Main s :: (a,b) => s{a => b,b => a}',[b'ab']+domain,lambda b:b[::-1] if len(b)==2 else None)
  group('tail','Main (_ : xs) => xs',[b'abc']+domain,lambda b:b[1:] if b else None)
  group('pick','Main (a,b) => Pick (a,b)\nPick (x,y) => (x)',[b'ab']+domain,lambda b:b[:1] if len(b)==2 else None)
  group('helper','Main xs => Swap xs\nSwap (a,b) => (b,a)',[b'ab']+domain,lambda b:b[::-1] if len(b)==2 else None)
  group('map','Main xs => Copy xs\nCopy () => ()\nCopy (x : xs) => (x : Copy xs)',seq,lambda b:b)
  group('reverse','Main xs => Turn (xs,())\nTurn ((),ys) => ys\nTurn ((x : xs),ys) => Turn (xs,(x : ys))',seq,lambda b:b[::-1])
  group('join','Main xs => Join (xs,(42))\nJoin ((),ys) => ys\nJoin ((x : xs),ys) => (x : Join(xs,ys))',seq,lambda b:b+b'*')
  group('repeat','Main (a,b) => Same (a,b)\nSame (#v,#v) => (1)\nSame (_,_) => (0)',[b'aa']+domain,lambda b:bytes([int(b[0]==b[1])]) if len(b)==2 else None)
  group('composition','Main xs => Keep Keep xs\nKeep x => x',seq,lambda b:b)
  group('right','Main (a,b) => Right (a : b)\nRight (_ : x) => (x)',[b'ab']+domain,lambda b:b[1:] if len(b)==2 else None)
  return rows
if __name__=='__main__':print(json.dumps(main(),indent=2))

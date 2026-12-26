"""Time build.sh, including output writes and the real old HIT path."""
import sys,time,subprocess as sp,csv,hashlib,re
from pathlib import Path

def compare(before,after):
    out=csv.writer(sys.stdout,delimiter='\t',lineterminator='\n')
    out.writerow(['goal','variant','round','seconds','guestSteps','sha256'])
    for goal,repeats in [('reverse',3),('onlySub',1)]:
        digest=None
        def invoke(tree,kind,i):
            nonlocal digest
            args=['sh','tool/build.sh','build/core.elf',goal,'build/repeat']
            if kind=='before':
                args.append('refresh')
            t=time.monotonic()
            r=sp.run(args,cwd=tree,capture_output=True,check=True)
            elapsed=time.monotonic()-t
            hit=kind=='hit'
            assert r.stdout.startswith(b'HIT ' if hit else b'BUILD ')
            image=(tree/'build/repeat.elf').read_bytes()
            h=hashlib.sha256(image).hexdigest()
            digest=digest or h
            assert digest==h
            steps=sum(map(int,re.findall(rb'^exit=0 steps=(\d+)',r.stderr,re.M)))
            assert (steps==0)==hit
            if tree==after:
                assert not (tree/'build/cache').exists() and not (tree/'build/repeat.src').exists()
                assert r.stderr.count(b'stream exchanges=')==1
            out.writerow([goal,kind,i,format(elapsed,'.6f'),steps,h])
            sys.stdout.flush()
        for i in range(repeats):
            if i%2:invoke(after,'after',i+1)
            invoke(before,'before',i+1)
            if not i%2:invoke(after,'after',i+1)
        for i in range(5):invoke(before,'hit',i+1)
        invoke(after,'repeat',1)
if __name__=='__main__':
    if not __debug__: raise RuntimeError('enable assertions')
    compare(*map(Path,sys.argv[1:]))

"""Independent v15 VM build driver and an isolated r6-only compilation."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from time import monotonic
from common import ROOT,R5,SOURCE,RELEASE,SEED,GUEST,FLAGS,require,digest,record
from meter import directory

GUEST_CODE=R5/'baseline/check/Guest.c'


def execute(where,image,input_bytes,want,log,name,status=0):
    before=monotonic()
    # Local basenames, empty environment and pipes only. The offline VM
    # can perform one-byte I/O and exit. There is no guest open operation.
    p=subprocess.run(['./guest',image],cwd=where,env={},input=input_bytes,
                     capture_output=True,timeout=650)
    stats=json.loads(p.stderr)
    require(p.returncode==stats['status']==status and stats['size']==len(p.stdout) and
            stats['steps']>0 and (want is None or want==p.stdout),name,'different independent result')
    log[name]=dict(compiler=digest(where/image),input=digest(input_bytes),output=digest(p.stdout),
                   bytes=len(p.stdout),expected=None if want is None else digest(want),guest=stats,
                   seconds=round(monotonic()-before,4))
    return p.stdout


def check(out,seed,chain,vm):
    require(digest(seed)==digest(SEED),'unexpected seed')
    legacy=out/'original-driver'
    legacy.mkdir(parents=True)
    subprocess.run(['gcc',*FLAGS,GUEST_CODE,'-o',legacy/'guest'],check=True,timeout=120)
    shutil.copyfile(seed,legacy/'seed')
    source=SOURCE.read_bytes()
    log={}
    compiler='seed'
    block=open(legacy/'guest','rb').read()
    for gen in ('g1','g2','g3'):
        image=execute(legacy,compiler,source,(chain/(gen+'.elf')).read_bytes(),log,gen)
        (legacy/gen).write_bytes(image)
        compiler=gen
    require((legacy/'g2').read_bytes()==image==RELEASE.read_bytes(),'not release')
    execute(legacy,'g3',source,image,log,'direct')
    isolated=out/'standalone'
    isolated.mkdir()
    # Exactly the VM, one reconstructed compiler and the source are present
    # initially. The r5 VM and chain are unavailable to the guest.
    shutil.copy2(vm,isolated/'guest')
    shutil.copy2(chain/'g2.elf',isolated/'compiler')
    shutil.copy2(chain/'Verto.vt',isolated/'source')
    inventory={f.name:digest(f) for f in sorted(isolated.iterdir())}
    require(set(inventory)=={'guest','compiler','source'} and
            inventory['compiler']==digest(image) and inventory['source']==digest(source),'contaminated input')
    solo={}
    src=(isolated/'source').read_bytes()
    fresh=execute(isolated,'compiler',src,image,solo,'self')
    (isolated/'rebuilt').write_bytes(fresh)
    for name,raw,expected in [('Echo',bytes(range(256)),bytes(range(256))),
                              ('Sharing',b'abcdefgh'*2048,b'LRLR'),
                              ('DoubleReverse',bytes(range(251))*128,bytes(range(251))*128),
                              ('LateFailure',b'F',b'')]:
        sample=R5/'examples/Echo.vt' if name=='Echo' else ROOT/'tests/runtime'/(name+'.vt')
        obj=execute(isolated,'rebuilt',sample.read_bytes(),None,solo,name+'-compile')
        directory(obj)
        require(obj!=fresh,'returned self')
        (isolated/'sample').write_bytes(obj)
        execute(isolated,'sample',raw,expected,solo,name+'-run',int(name=='LateFailure'))
    bad=b'\nMain x => [x,,x]\n'
    execute(isolated,'rebuilt',bad,b'',solo,'reject',1)
    report=dict(passed=True,baseline_runner_source=digest(GUEST_CODE),runner=digest(block),
                original=log,initial_files=inventory,isolated=solo,directory=directory(fresh))
    record(out/'result.json',report)
    print('PASS independent bootstrap under unmodified v15 Guest.c. Isolated G2 rebuilt itself '
          'and ran four independent streams.',flush=True)
    return report


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('chain',type=Path)
    ap.add_argument('--seed',type=Path,default=SEED)
    ap.add_argument('--vm',type=Path,default=GUEST)
    a=ap.parse_args()
    check(a.out.resolve(),a.seed.resolve(),a.chain.resolve(),a.vm.resolve())

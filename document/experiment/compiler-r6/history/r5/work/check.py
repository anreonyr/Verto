"""Run programs only inside the bundled offline RV64I interpreter."""
from pathlib import Path
import json,sys,subprocess,tempfile
from collections import Counter
test=Path('tests')
compiler=sys.argv[1] if len(sys.argv)>1 else 'Verto.elf'
failures=[]
stats=Counter()
def load(name):
    return json.loads((test/(name+'.json')).read_text())
def run(img,data):
    r=subprocess.run(['./guest',img],input=data if isinstance(data,bytes) else data.encode('latin1'),capture_output=True)
    diag=json.loads(r.stderr)
    assert diag['status']==r.returncode
    return r.returncode,r.stdout,diag['marker']
def check(name,ok,details):
    if not ok:
        print('FAIL',name,details,flush=True)
        failures.append(name)
def compile(src):
    rc,b,m=run(compiler,src)
    check(src[:120],rc==0 and b.startswith(b'\x7fELF'),(rc,m))
    if not rc: prog.write_bytes(b)
    return rc==0
with tempfile.TemporaryDirectory() as d:
    prog=Path(d)/'program.elf'
    for vt in sorted(test.glob('*.vt')):
        if not compile(vt.read_text()):continue
        for arg,want in load(vt.stem):
            r=run(prog,arg)
            check((vt.name,arg),r[:2]==(int(want==None),(want or '').encode()),r)
            stats['local executions']+=1
    for name,src in load('Reject').items():
        rc,b,m=run(compiler,src)
        check(name,rc==1 and not b,(rc,m))
        stats['local rejections']+=1
    for kind in ['Lines','Declarations']:
        for row in load(kind):
            name,src=row[:2]
            want=row[2] if len(row)==3 else None
            rc,b,m=run(compiler,src)
            if isinstance(want,str):
                check(name,rc==0,(rc,m))
                if rc==0:
                    prog.write_bytes(b)
                    result=run(prog,'X' if kind=='Lines' else '')
                    check(name,result[:2]==(0,want.encode('latin1')),result)
            else:
                check(name,rc==1 and not b and (want==None or want==m),(rc,m))
                if kind=='Lines':
                    orig=run('../baseline/Verto.elf',src)
                    check(name,orig[:2]==(rc,b) and orig[2]==m,(orig[2],m))
            stats[kind]+=1
    for row in load('Check'):
        if not compile(row['source']+'\n'):continue
        r=run(prog,'')
        check(row['name'],r[:2]==(row['rc'],row['expected'].encode('latin1')) and (row['marker']==None or row['marker']==r[2]),r)
        stats['Observe']+=1
    if compile('\nMain xs => xs\n'):
        data=bytes(range(256))
        check('all octets',run(prog,data)==(0,data,-1),'byte identity')
        stats['all octets']+=1
print(dict(stats),sum(stats.values()),'checks,',len(failures),'failed')
if failures: sys.exit(1)

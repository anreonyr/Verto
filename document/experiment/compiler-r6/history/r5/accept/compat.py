"""Compare the old grammar and the opt-in grammar on historical inputs."""
from pathlib import Path
import json, subprocess, sys
root=Path(__file__).resolve().parents[1]
vm=Path(sys.argv[1]).resolve()
before=root/'work/Verto.elf'
after=Path(sys.argv[2]).resolve()
cases=root/'work/tests'
def load(key):
    return json.loads((cases/(key+'.json')).read_text())
def run(compiler,source):
    p=subprocess.run([vm,compiler],input=source.encode('latin1'),capture_output=True,timeout=90)
    info=json.loads(p.stderr)
    if p.returncode not in (0,1) or p.returncode!=info['status']:
        raise RuntimeError(p.stderr[:400])
    return p.returncode,p.stdout,info['marker']
samples=[(p.name,p.read_text()) for p in sorted(cases.glob('*.vt'))]
samples.extend(load('Reject').items())
for key in ('Lines','Declarations'):
    samples.extend((x[0],x[1]) for x in load(key))
samples.extend((q['name'],q['source']+'\n') for q in load('Check'))
good=errors=fail=0
for name,src in samples:
    row,sep,body=src.partition('\n')
    marked=row+sep+'//%v1\n'+body if sep else src
    x,y=run(before,src),run(after,marked)
    if x!=y:
        print('MISMATCH',name,[(rc,len(data),mark) for rc,data,mark in [x,y]],flush=True)
        fail+=1
    elif x[0]: errors+=1
    else: good+=1
print(good,'identical compiled images,',errors,'identical rejections,',fail,'different')
sys.exit(1 if fail else 0)

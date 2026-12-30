"""Read proposal source directly with the supplied RV64I compiler, then run the guest."""
from pathlib import Path
import json,sys,subprocess,tempfile
root=Path(__file__).resolve().parents[1]
target=root/'targets'
if len(sys.argv) not in (3,4): raise SystemExit('python3 accept/maze.py guest release/Verto.elf [example.vt]')
guest,compiler=map(lambda x: Path(x).resolve(),sys.argv[1:3])
src=Path(sys.argv[3]) if len(sys.argv)==4 else target/'Maze.vt'
def run(image,data):
    p=subprocess.run([str(guest),str(image)],input=data,capture_output=True,timeout=150)
    if p.returncode!=0 or json.loads(p.stderr)['status']!=0:
        raise RuntimeError((str(image),p.stderr[:500],p.stdout[:70]))
    return p.stdout
with tempfile.TemporaryDirectory() as d:
    elf=Path(d)/'maze.elf'
    code=run(compiler,src.read_bytes())
    if code[:4]!=b'\x7fELF' or code[18:20]!=b'\xf3\0':raise RuntimeError('No RISC-V ELF')
    elf.write_bytes(code)
    cases=json.loads((target/'cases.json').read_text())+json.loads((target/'small.json').read_text())
    if len(cases)!=1060:raise RuntimeError('wrong case count')
    for i,row in enumerate(cases):
        data=row['input'].encode('ascii')
        raw=run(elf,data)
        if raw!=row['expected'].encode('ascii'):raise RuntimeError((i,row,raw[:100]))
    print('PASS 1060 maze inputs, exact output, demo',cases[0]['expected'])

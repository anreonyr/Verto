"""Final gates, expected to fail on the r3 stage. No source preprocessing."""
from pathlib import Path
import json, subprocess, sys, tempfile
root=Path(__file__).resolve().parents[1]
vm, compiler=[Path(s).resolve() for s in sys.argv[1:]]
def run(elf,data):
    p=subprocess.run([vm,elf],input=data,capture_output=True,timeout=90)
    info=json.loads(p.stderr)
    if p.returncode!=info['status'] or info['size']!=len(p.stdout):raise ValueError(info)
    return p.returncode,p.stdout,info['marker']
failed=0
with tempfile.TemporaryDirectory() as d:
    for name in ['Copy','Indirect']:
        code,image,marker=run(compiler,(root/'targets'/(name+'.vt')).read_bytes())
        if code or not image.startswith(b'\x7fELF'):
            if code and image: raise ValueError('partial image at failure')
            print('FAIL',name,'compilation',code,'marker',marker)
            failed+=1
            continue
        elf=Path(d)/(name+'.elf')
        elf.write_bytes(image)
        samples=[b'',b'A',b'ABC',b'XY',b'YX',b'AA',bytes([0,255]),bytes([255,0])]
        for x in samples:
            want=b'' if len(x)!=2 else b'A'+x[1:] if name=='Copy' else x
            result=run(elf,x)
            if result[:2]!=(0,want):raise ValueError((name,x,want,result))
        print('PASS',name,len(samples),'input cases')
if failed:sys.exit(1)

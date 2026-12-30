"""Compile all canonical data trees up to five Pairs with the shipped RV64I compiler."""
from pathlib import Path
import argparse, concurrent.futures, hashlib, json, subprocess, sys, tempfile, time
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('root',type=Path,help='Verto-Compiler-r6 root')
parser.add_argument('--jobs',type=int,default=2)
parser.add_argument('--batch',type=int,default=64)
parser.add_argument("--guest",type=Path)
parser.add_argument("--compiler",type=Path)
parser.add_argument('--report',type=Path)
parser.add_argument('--pilot',action='store_true')
args=parser.parse_args()
root=args.root.resolve()
sys.path.insert(0,str(root/'history/r5/accept'))
from tree_reference import render
from tree_shapes import preorder
from structures import run
def digest(b): return hashlib.sha256(b).hexdigest()
guest=args.guest or root/'guest'
compiler=args.compiler or root/'release/Verto.elf'
groups=[[None,'a','b']]
for i in range(1,6):
    groups.append([(l,r) for m in range(i) for l in groups[m] for r in groups[i-m-1]])
inputs=[v for group in groups for v in group]
assert len(inputs)==34491
def check_group(start):
    data=None
    items=inputs[start:start+args.batch]
    for x in reversed(items):
        data=x,data
    expr=render(data).replace('a',"'a'").replace('b',"'b'")
    src=f"""
Main _ => Probe (Wrap {expr})
Wrap xs => Cell {{ xs xs }}
Probe c => Inspect [&c, #c, c]
Inspect [a, a, Cell {{ a a }}] => Encode [a, ~]
Encode [~, t] => ['N' : t]
Encode [[l : r], t] => ['P' : Encode [l, Encode [r, t]]]
Encode [c, t] => [c : t]
""".encode('ascii')
    comp=subprocess.run([guest,compiler],input=src,capture_output=True,timeout=150)
    stats=json.loads(comp.stderr)
    assert comp.returncode==stats['status']==0 and stats['size']==len(comp.stdout) and comp.stdout.startswith(b'\x7fELF'),(start,stats)
    with tempfile.TemporaryDirectory() as folder:
        elf=Path(folder)/'tree.elf'
        elf.write_bytes(comp.stdout)
        status,out,marker=run(guest,elf,b'')
        assert status==0 and marker==-1 and out==preorder(data),(start,status,marker,out[:64])
    return dict(first=start,trees=len(items),source=digest(src),elf=digest(comp.stdout),
                output=digest(out),output_bytes=len(out),compile_steps=stats['steps'])
work=range(0,len(inputs),args.batch)
if args.pilot: work=[0,3913,15745,22019,33789]
start=time.monotonic()
results=[]
print('Compiler',digest(compiler.read_bytes()),'batch size',args.batch,flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
    for i,result in enumerate(pool.map(check_group,work)):
        results.append(result)
        if args.pilot or i%50==0:
            print('PASS batch',i,'first',result['first'],'steps',result['compile_steps'],'elapsed',round(time.monotonic()-start,3),flush=True)
if not args.pilot:
    assert sum(row['trees'] for row in results)==len(inputs)
    assert sum(row['output_bytes'] for row in results)==sum(len(g)*(2*n+2) for n,g in enumerate(groups))+len(results)
    print('PASS',len(inputs),'canonical static trees in',len(results),'compiled and executed ELF batches')
    print('PASS Site, Form, repeated equality, Cell pattern and all preorder bytes including Nil')
    if args.report:
        args.report.write_text(json.dumps(dict(compiler=digest(compiler.read_bytes()),group_counts=[len(a) for a in groups],batches=results),indent=2)+'\n')

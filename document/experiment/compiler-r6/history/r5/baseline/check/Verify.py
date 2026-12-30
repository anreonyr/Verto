"""Check counters and provenance. Add --profile or --tests for a fresh replay."""
import argparse, concurrent.futures, csv, hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
os.chdir(root)
result = Path('results')
prior = Path('check/Head.elf')
current = Path('Verto.elf')
source = Path('Verto.vt')
digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--profile',action='store_true')
parser.add_argument('--tests',action='store_true')
parser.add_argument('--jobs',type=int,default=2)
args=parser.parse_args()
if not __debug__: raise RuntimeError('Enable Python assertions')
if (root/'SHA256SUMS').exists():
    for entry in Path('SHA256SUMS').read_text().splitlines():
        h, name=entry.split('  ',1)
        assert digest(Path(name))==h, name
boot=json.loads((result/'Bootstrap.json').read_bytes())
assert (boot['source'],boot['seed'],boot['image'])==(digest(source),digest(prior),digest(current))
core=json.loads(Path('check/Inputs.json').read_bytes())['Rewrite.vt'].encode()
assert hashlib.sha256(core).hexdigest()==boot['core']=='b9f940eb35a24c8d3fcfd479edda42654886f4e311c75db421f48c7b67a62666'
assert len([l for l in core.splitlines() if l.strip() and not l.startswith(b'//')])==21
assert len(boot['generations'])==3 and len(boot['controls'])==4
assert all(g['status']==0 for g in boot['generations'])
tests="""Alias Audit Blocked Boundary Bridge Carry Compare Credit Cross CrossMark Declarations Depth Diamond Exhaust Extra Groups Invalid Join Junction Keys Knots-profile Knots Lifetime Lines Long Lookup Member Observe Output Overlap Paths Pressure Progress Projection-copy-scale Projection-copy Projection-scale Projection Proof Reenter Rejoin Repeated Restore Reuse Shapes Skew-four Skew Surplus Trace Traversal Width Witness""".split()
for name in tests:
    assert (result/(name+'.log')).stat().st_size, name

def execute(cmd,**kwargs):
    return subprocess.run(cmd,stdout=subprocess.PIPE,check=True,**kwargs).stdout

with tempfile.TemporaryDirectory(prefix='verto-verify-') as tmp:
    old=Path(tmp)/'Verto.vt'
    execute(['patch','--silent','--batch','--fuzz=0','-o',str(old),str(source),'check/Previous.patch'])
    (old.parent/'Verto.elf').write_bytes(prior.read_bytes())
    assert digest(old)=='e459a90282015947a3a6e0b3d20ad902bd395c1c5c42526c001c40a799b07b44'
    for file in [old,source]:
        assert file.read_bytes().count(core)==1
    def kernel(p):
        return p.read_bytes().split(b'Kernel ~ => (')[1].split(b'// 6d   Image')[0]
    assert kernel(old)==kernel(source)
    configs={'14':(old,prior,old,prior),'15':(source,current,source,current),'Fixed14':(source,current,old,prior)}
    def check(k):
        src,compiler,feed,image=configs[k]
        label='14' if k=='14' else '15'
        syms=result/('Symbols'+label+'.tsv')
        table=result/('Allocation'+k+'.tsv')
        raw=table.with_suffix('.json')
        j=json.loads(raw.read_bytes())
        assert [j[x] for x in ('source','compiler','image')]==list(map(digest,[feed,compiler,image]))
        assert j['size']==image.stat().st_size
        t=next(csv.DictReader(table.read_text().splitlines(),delimiter='\t'))
        for item in 'slots fresh reused freed liveAtExit read0 read1 readMany atPeak printed printedAtPeak'.split():
            assert int(t[item])==sum(r[item] for r in j['sites']),item
        assert j['allocated']==32*int(t['slots'])
        assert j['peak']==32*int(t['atPeak'])
        assert j['size']==int(t['printed'])
        if k=='15':
            g=boot['generations'][-1]
            assert [j[x] for x in ('steps','allocated','peak','stack','size','collections','image')]==[g[x] for x in ('steps','allocated','heapPeak','stack','size','collections','hash')]
        assert execute([sys.executable,'check/AllocationTable.py',str(raw)])==table.read_bytes()
        if args.profile:
            if k!='Fixed14':
                assert execute([sys.executable,'check/Symbols.py','--source',str(src),'--image',str(compiler)])==syms.read_bytes()
            cmd=[sys.executable,'check/Allocation.py',str(src.parent),'--map',str(syms)]
            if feed!=src:cmd+=['--input',str(feed),'--expect',str(image)]
            assert json.loads(execute(cmd))==j,k
        print('PASS',k,j['steps'],j['allocated'],j['peak'],j['stack'],j['size'],flush=True)
    def test(name):
        program,*opts=name.split('-')
        cmd=['node','--permission','--allow-fs-read=.']
        use_old=program in ['Lookup','Output']
        if use_old:cmd+=['--allow-fs-read='+str(old)]
        cmd+=['check/'+program+'.mjs']+['--'+o for o in opts]
        if use_old:cmd.append(str(old))
        log=execute(cmd)
        if name=='Bootstrap':assert json.loads(log)==boot
        else:assert log.strip()
        print('PASS',name,flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(check,configs))
        if args.tests:list(pool.map(test,['Bootstrap']+tests))
print('PASS original input, 21 Core lines, unchanged kernel, allocation totals and test inventory')

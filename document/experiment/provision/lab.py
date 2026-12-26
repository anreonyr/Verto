"""Compare a separate Verto provider experiment with the original grouped source tree.
Run at the repository root. Everything except the guest build tools lives
in one temporary directory, or a new directory passed via --out.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse, json, shutil, subprocess, sys, tempfile
from view import build, snapshot, publish, sha

here=Path(__file__).resolve().parent
# Pin the Git tree so re-created commits with the same files work too.
baseline='1bd62c0c043de6f28179d56278e324478cf60c34'
goals='reverse core mixed onlySub position interpret addi lift link pairs audit onlyAdd search final map'.split()

def stock(src,g,out):
    with out.with_suffix('.elf').open('wb') as dest, out.with_suffix('.log').open('wb') as log:
        subprocess.run(['build/supply','tool/seed.elf',src,g,out.with_suffix('.src')],stdout=dest,stderr=log,check=True)

def prepare(work):
    # Fixed fixture setup. Do not infer the installed set from a file scan.
    subprocess.run(['make','build/run','build/supply'],check=True)
    assert sha(Path('tool/seed.elf').read_bytes())=='fa7229bfbbdbe718c3089f37f652ee5ac2e68a1e4ba3b1ef0f03ddcb1aeaf1df'
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)
        archive=subprocess.check_output(['git','archive',baseline,'source'])
        subprocess.run(['tar','xf','-'],cwd=p,input=archive,check=True)
        shutil.copytree(p/'source',work/'old')
        subprocess.run(['git','apply','--unidiff-zero',here/'projects.patch'],cwd=p,check=True)
        shutil.copytree(p/'source',work/'source')
    publisher=work/'publisher'
    pub=publisher/'source'
    for k in ['Library','Language']:
        shutil.copytree(work/'old'/k,pub/k)
    (pub/'Build.vt').write_text('publish () => (("Language","Assembly"),"Publish",())\n')
    assembly=pub/'Language/Assembly'
    p=assembly/'Project.vt'
    p.write_text(p.read_text().replace('"Supply.vt"','"Supply.vt","Publish.vt"').replace('"Project Demand"','"Project Demand Publish"'))
    shutil.copyfile(here/'Publish.vt',assembly/'source/Publish.vt')
    stock(pub,'publish',publisher/'pub')
    loc=(here/'providers.txt').read_text().splitlines()
    costs=publish(work/'source',loc,publisher/'pub.elf',work/'releases')
    assert len(costs)==17
    (work/'publish-cost.json').write_text(json.dumps(costs,indent=2))
    (work/'latest').mkdir()

def compare(work,g):
    previous=work/'old'/g
    stock(work/'old',g,previous)
    dest=work/'latest'/g
    view,row=build(work/'source',work/'releases',g,dest)
    assert dest.with_suffix('.elf').read_bytes()==previous.with_suffix('.elf').read_bytes()
    if g=='core':assert dest.with_suffix('.elf').read_bytes()==Path('tool/seed.elf').read_bytes()
    if g=='onlySub':
        assert 'Compiler/Public/Fields' in view.keys and 'Compiler/Public/ISA' not in view.keys
        assert not any(x.endswith('/ISA.vt') for x in view.reads)
    if g in ('mixed','map'):
        assert 'Reader/Project.vt' not in view.keys and 'Evaluator/Project.vt' not in view.keys
    tree=work/('package-'+g)
    snapshot(view,tree)
    subprocess.run(['build/supply','--check',tree,g,dest.with_suffix('.src')],check=True)
    if g in ('reverse','core','mixed','onlySub'):
        copy=work/('cold-'+g)
        stock(tree,g,copy)
        for ext in ['.src','.elf']:
            assert copy.with_suffix(ext).read_bytes()==dest.with_suffix(ext).read_bytes()
    print('PASS',g,row['elf'],'bytes',row['total_steps'],'steps',flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--all',action='store_true')
    parser.add_argument('-j',type=int,default=1)
    args=parser.parse_args()
    if not __debug__ or args.j<1:parser.error('need assertions and at least one job')
    work=args.out.resolve() if args.out else Path(tempfile.mkdtemp(prefix='verto-provided-'))
    if args.out:work.mkdir()
    print('Output',work,flush=True)
    prepare(work)
    compare(work,'reverse')
    subprocess.run([sys.executable,'-B',here/'check.py',work,work/'source'],check=True)
    if args.all:
        with ThreadPoolExecutor(max_workers=args.j) as pool:
            list(pool.map(lambda g:compare(work,g),goals[1:]))
if __name__=='__main__':main()

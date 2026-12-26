"""Build the structural experiment outside the current checkout.
Run at Verto's root. --all also tests the 15 targets, input closures and execution.
"""
from pathlib import Path
import argparse,csv,hashlib,shutil,sys,subprocess,tempfile,re
from concurrent.futures import ThreadPoolExecutor
from cold import parse
here=Path(__file__).resolve().parent
# Pin the Git tree so re-created commits with the same files work too.
base='1bd62c0c043de6f28179d56278e324478cf60c34'
goals={x['goal']:x for x in csv.DictReader((here/'evidence/before.tsv').open(),delimiter='\t')}
def prepare(out):
    old=out/'old'
    new=out/'new'
    old.mkdir()
    tar=subprocess.check_output(['git','archive',base,'Makefile','source','tool','test/proof'])
    subprocess.run(['tar','xf','-'],cwd=old,input=tar,check=True)
    shutil.copytree(old,new)
    with tempfile.TemporaryDirectory() as tmp:
        t=Path(tmp)
        shutil.copytree(old/'tool',t/'tool')
        subprocess.run(['git','apply','--unidiff-zero',here/'transport.patch'],cwd=t,check=True)
        shutil.copyfile(t/'tool/supply.c',new/'tool/supply.c')
    for tree in [old,new]:
        subprocess.run(['make','build/run','build/supply'],cwd=tree,check=True)
    # The old compiler still needs its own metadata to compile the new assembly.
    bridge=out/'bridge'
    shutil.copytree(old/'source',bridge)
    for f in ('Visit.vt','Paths.vt','Supply.vt'):
        for tree in (bridge,new/'source'):
            shutil.copyfile(here/'Assembly'/f,tree/'Language/Assembly/source'/f)
    shutil.copyfile(here/'Assembly/Bridge.vt',bridge/'Language/Assembly/Project.vt')
    markers=list((new/'source').rglob('Project.vt'))
    assert len(markers)==17
    for f in markers:f.unlink()
    shutil.copytree(here/'Project',new/'source/Project')
    shutil.copyfile(here/'Build.vt',new/'source/Build.vt')
    return old,bridge,new

def compile_at(cwd,src,image,goal,dest):
    with dest.with_suffix('.log').open('wb') as log,dest.with_suffix('.elf').open('wb') as data:
        subprocess.run(['build/supply',image,src,goal,dest.with_suffix('.src')],cwd=cwd,
                       check=True,stdout=data,stderr=log)
    subprocess.run(['build/supply','--check',src,goal,dest.with_suffix('.src')],cwd=cwd,check=True)
    b=dest.with_suffix('.elf').read_bytes()
    steps=sum(map(int,re.findall(rb'^exit=0 steps=(\d+)',dest.with_suffix('.log').read_bytes(),re.M)))
    print('BUILT',dest.relative_to(cwd.parent),len(b),'bytes',steps,'steps',flush=True)
    return b

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--all',action='store_true')
    parser.add_argument('-j',type=int,default=2)
    opts=parser.parse_args()
    if not __debug__ or opts.j<1:parser.error('enable assertions and use at least one job')
    out=opts.out.resolve() if opts.out else Path(tempfile.mkdtemp(prefix='verto-requests-'))
    if opts.out:out.mkdir()
    print('Output',out,flush=True)
    old,bridge,new=prepare(out)
    build=new/'build'
    ori=old/'build'
    def control(g):
        return compile_at(old,old/'source',old/'tool/seed.elf',g,ori/g)
    stage=compile_at(old,bridge,old/'tool/seed.elf','core',old/'stage')
    candidate=old/'stage.elf'
    def check(g):
        result=compile_at(new,new/'source',candidate,g,build/g)
        if g=='core':assert result==stage
        elif g!='interpret':assert hashlib.sha256(result).hexdigest()==goals[g]['elfSHA256']
        target,_,files=parse((build/(g+'.src')).read_bytes())
        assert target==g
        if g=='onlySub':
            assert any(k.endswith('/Fields.vt') for k in files)
            assert not any(k.endswith('/ISA.vt') for k in files)
        if g in ('mixed','map'):
            assert 'Project/Evaluator.vt' in files and 'Project/Reader.vt' in files
            assert not any(k.endswith('/Evaluator/source/Core.vt') for k in files)
    check('reverse')
    check('core')
    for test in ('cases.py','extra.py','transport.py'):
        subprocess.run([sys.executable,'-B',here/test,build/'core.elf'],check=True,cwd=new)
    if not opts.all:return
    names=compile_at(new,new/'source',candidate,'all',build/'all').decode().split()
    assert set(names)==set(goals)-{'core','onlyAdd','onlySub'}
    with ThreadPoolExecutor(max_workers=opts.j) as pool:
        list(pool.map(check,[g for g in goals if g not in ('core','reverse')]))
    for goal in ('reverse','core','onlySub','mixed'):
        subprocess.run([sys.executable,'-B',here/'cold.py',build,goal],check=True,cwd=new)
    shutil.copyfile(old/'tool/seed.elf',ori/'core.elf')
    for g in ['interpret','mixed']:assert hashlib.sha256(control(g)).hexdigest()==goals[g]['elfSHA256']
    for test in ['bench','observe']:
        with (build/(test+'.json')).open('wb') as f:
            subprocess.run([sys.executable,'-B',here/(test+'.py'),old,new],stdout=f,check=True)
    subprocess.run([sys.executable,'-B',here/'verify.py',new,build,ori,build],check=True)
    print('PASS all experiments')
if __name__=='__main__':main()

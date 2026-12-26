"""Assemble the experiment from the frozen seed, without editing the checkout."""
from pathlib import Path
import argparse, csv, hashlib, shutil, subprocess as sp, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

here = Path(__file__).resolve().parent
prior = here.parent/'requests'
sys.path.insert(0,str(prior))
import lab

def call(args,cwd=None,output=None):
    if output is None:
        sp.run(args,cwd=cwd,check=True)
    else:
        with output.open('wb') as f:
            sp.run(args,cwd=cwd,check=True,stdout=f)

def copy_changes(before,after):
    shutil.copytree(before,after,ignore=shutil.ignore_patterns('build','profile.py'))
    shutil.copytree(here/'overlay',after,dirs_exist_ok=True)
    call(['git','apply','--unidiff-zero',here/'backend.patch'],cwd=after)
    call(['make','build/run','build/supply'],cwd=after)

def bootstrap(out):
    old,source,before=lab.prepare(out)
    # First regenerate the exact structural compiler with the repository seed.
    ref=before/'build/core.elf'
    base=lab.compile_at(old,source,old/'tool/seed.elf','core',old/'stage')
    with (prior/'evidence/targets.tsv').open() as f:
        controls={r['goal']:r for r in csv.DictReader(f,delimiter='\t')}
    assert hashlib.sha256(base).hexdigest()==controls['core']['structuralSHA256']
    ref.write_bytes(base)
    after=out/'resume'
    copy_changes(before,after)
    # Teach the previous packet driver to emit a channel. This bridge
    # builds just core. Its temporary entry supplies the one extra binding
    # that the old 3-field Build descriptor cannot yet express.
    bridge=out/'driver'
    shutil.copytree(before/'source',bridge)
    backend=Path('Language/Compiler/source')
    for name in ['Machine/Channel.vt','Machine/Lower.vt','Machine/Runtime.vt','Image/LinkImage.vt']:
        shutil.copyfile(after/'source'/backend/name,bridge/backend/name)
    project=bridge/'Project/Compiler.vt'
    project.write_text(project.read_text().replace('"Runtime.vt"','"Runtime.vt","Channel.vt"')
        .replace('Address Literal"','Address Literal Send Reset Buffer Receive ReturnBytes"'))
    entry=bridge/backend/'Main.vt'
    key=','.join(map(str,b'\xfdCompiler\0Exchange'))
    entry.write_text(entry.read_text().split('\nBuild ((')[0]+
        f'\nBuild ((entry,rules)) => Bridge (entry,rules,(({key})))\n'
        'Bridge (entry,rules,port) => LinkImage (entry,Native(Binary(rules),port),Alphabet(Bytes(())),port)\n')
    lab.compile_at(before,bridge,ref,'core',before/'driver')
    src=out/'first'
    shutil.copytree(after/'source',src)
    build=src/'Build.vt'
    build.write_text(build.read_text().replace(',("Compiler","Exchange")',''))
    seed=lab.compile_at(before,src,before/'driver.elf','core',before/'first')
    (after/'tool/seed.elf').write_bytes(seed)
    return before,after

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--all',action='store_true')
    parser.add_argument('-j',type=int,default=2)
    opt=parser.parse_args()
    if not __debug__ or opt.j<1:parser.error('keep assertions enabled and use at least one job')
    out=opt.out.resolve() if opt.out else Path(tempfile.mkdtemp(prefix='verto-resume-'))
    if opt.out:out.mkdir()
    print('Experiment',out,flush=True)
    before,after=bootstrap(out)
    a,b=before/'build',after/'build'
    def build(goal):
        result=lab.compile_at(after,after/'source',after/'tool/seed.elf',goal,b/goal)
        if goal=='core':assert result==(after/'tool/seed.elf').read_bytes()
        return result
    build('core')
    build('reverse')
    for test in [prior/'cases.py',prior/'extra.py',prior/'transport.py',here/'edges.py']:
        call([sys.executable,'-B',test,b/'core.elf'],after)
    if not opt.all:
        call([sys.executable,'-B',here/'channel.py',b/'core.elf'],after)
        return
    names=build('all')
    assert set(names.decode().split())==set(lab.goals)-{'core','onlyAdd','onlySub'}
    with ThreadPoolExecutor(max_workers=opt.j) as pool:
        list(pool.map(build,[g for g in lab.goals if g not in ('core','reverse')]))
    call([sys.executable,'-B',here/'channel.py',b/'core.elf'],after)
    call([sys.executable,'-B',here/'control.py',before,after,str(opt.j)])
    for goal in ['all','interpret','mixed']:
        data=lab.compile_at(before,before/'source',a/'core.elf',goal,a/goal)
        if goal=='all':assert data==names
    for goal in ('reverse','core','onlySub','mixed'):
        call([sys.executable,'-B',prior/'cold.py',b,goal],after)
    for probe in ('bench','observe'):
        call([sys.executable,'-B',prior/(probe+'.py'),before,after],output=b/(probe+'.json'))
    call([sys.executable,'-B',prior/'verify.py',after,b,a,b])
    call([sys.executable,'-B',here/'sites.py','reverse','onlySub'],after,b/'sites.tsv')
    call([sys.executable,'-B',here/'report.py',before,after])
    call([sys.executable,'-B',here/'wall.py',before,after],output=b/'wall.tsv')
    for report in ('control','sites','targets','readability'):
        assert (b/(report+'.tsv')).read_bytes()==(here/'evidence'/(report+'.tsv')).read_bytes(),report
    print('PASS',b)
if __name__=='__main__':main()

"""Check the complete corpus against the measured structural baseline."""
import csv, hashlib, re, sys
from pathlib import Path

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'requests'))
from cold import parse

def table(path):
    with path.open() as f:return {r['goal']:r for r in csv.DictReader(f,delimiter='\t')}

def save(path,rows):
    with path.open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys(),delimiter='\t',lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def compare(build):
    rows=[]
    ref=table(here.parent/'requests/evidence/targets.tsv')
    old=table(here/'evidence/replay.tsv')
    assert set(ref)==set(old) and len(ref)==15
    for name,r in ref.items():
        data=(build/(name+'.elf')).read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        b=old[name]
        log=(build/(name+'.log')).read_text()
        raw=(build/(name+'.src')).read_bytes()
        goal,script,items=parse(raw)
        assert goal==name and script==(build.parent/'source/Build.vt').read_bytes()
        assert list(items)==re.findall(r'^(?:read|run) (.+)$',log,re.M)
        for key,value in items.items():
            if not key.startswith('@/'):assert value==(build.parent/'source'/key).read_bytes()
        runs=[{k:int(v) for k,v in re.findall(r'(\w+)=(\d+)\b',line)}
              for line in log.splitlines() if line.startswith('exit=0 ')]
        slots=[v for k,v in items.items() if k.startswith('@/')]
        assert len(slots)==int(r['generatorSlots'])==len(runs)-1
        assert [len(s) for s in slots]==[x['output'] for x in runs[:-1]]
        assert sum(x['steps'] for x in runs[:-1])==int(b['generatorSteps'])
        assert log.count('stream exchanges=')==1
        facts={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',log.splitlines()[-1])}
        assert facts['exchanges']==len(items)
        assert facts['replies']==sum(map(len,items.values()))
        assert facts['initial']==1+sum(len(x)+len(str(len(x)))+2 for x in (goal.encode(),script))
        assert runs[-1]['input']==facts['initial']+facts['replies']
        assert runs[-1]['output']==facts['requests']+len(data)+1
        steps=sum(x['steps'] for x in runs)
        original=int(r['structuralSteps'])
        assert original==int(b['steps'])
        if name not in ('core','interpret'):
            assert digest==r['structuralSHA256']
            assert len(items)==int(r['wireKeys'])
        if name=='onlySub':
            assert any(k.endswith('/Fields.vt') for k in items)
            assert not any(k.endswith('/ISA.vt') for k in items)
        rows.append(dict(goal=name,startsBefore=b['compilerRuns'],startsAfter=1,keys=len(items),generators=len(slots),
            inBefore=b['compilerInputBytes'],inAfter=runs[-1]['input'],stepsBefore=original,stepsAfter=steps,
            changePct=round(100*(steps/original-1),3),heapBefore=b['peakGuestHeap'],heapAfter=max(x['heap'] for x in runs),
            stackBefore=b['peakGuestStack'],stackAfter=max(x['stack'] for x in runs),bytesBefore=r['structuralBytes'],
            bytesAfter=len(data),same=int(digest==r['structuralSHA256']),sha256=digest,auditSHA256=hashlib.sha256(raw).hexdigest()))
    save(build/'targets.tsv',rows)
    print('15 targets', {k:sum(int(r[k]) for r in rows) for k in
        'startsBefore startsAfter keys generators inBefore inAfter stepsBefore stepsAfter bytesBefore bytesAfter same'.split()})

def sizes(before,after):
    rows=[]
    for label,tree in [('before',before),('after',after)]:
        src=tree/'source'
        assembly=src/'Language/Assembly/source'
        driver=src/'Language/Compiler/source'
        host=[tree/'tool'/x for x in ('run.c','supply.c','build.sh','series.sh')]
        units=[src/'Build.vt',*(src/'Project').rglob('*.vt')]
        for kind,files in [('descriptors',units),('assembly',list(assembly.glob('*.vt'))),
            ('control',[assembly/'Visit.vt',assembly/'Supply.vt',assembly/'Paths.vt',driver/'Main.vt']),
            ('compiler',list(driver.rglob('*.vt'))),('host',host),('build',[tree/'tool/build.sh'])]:
            lines=[line.rstrip() for f in files for line in f.read_text().splitlines()
                   if line.strip() and not line.lstrip().startswith(('//','# '))]
            rows.append(dict(version=label,scope=kind,bytes=sum(f.stat().st_size for f in files),lines=len(lines),
                over100=sum(len(l)>100 for l in lines),maxColumns=max(map(len,lines))))
    save(after/'build/readability.tsv',rows)
    for name in ['run','supply']:
        print(name,*( (p/'build'/name).stat().st_size for p in (before,after)))
if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable assertions')
    old,new=map(Path,sys.argv[1:])
    compare(new/'build')
    sizes(old,new)

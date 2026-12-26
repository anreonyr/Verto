"""Run the new driver over *unchanged* structural sources, including old core."""
from pathlib import Path
import csv, hashlib, re, sys
from concurrent.futures import ThreadPoolExecutor
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'requests'))
from lab import compile_at
from cold import parse
from report import save, table

def control(before,after,jobs):
    directory=after/'build/control'
    directory.mkdir(exist_ok=True)
    baseline=table(here.parent/'requests/evidence/targets.tsv')
    old=table(here/'evidence/answers.tsv')
    def run(item):
        name,r=item
        data=compile_at(after,before/'source',after/'build/core.elf',name,directory/name)
        assert hashlib.sha256(data).hexdigest()==r['structuralSHA256']
        n,script,items=parse((directory/(name+'.src')).read_bytes())
        assert n==name and script==(before/'source/Build.vt').read_bytes()
        assert digest(items)==old[name]['sha256']
        log=(directory/(name+'.log')).read_text()
        assert log.count('stream exchanges=')==1
        steps=sum(map(int,re.findall(r'^exit=0 steps=(\d+)',log,re.M)))
        return dict(goal=name,keys=len(items),stepsBefore=r['structuralSteps'],stepsAfter=steps,
                    sameELF=1,sameAnswers=1,inputBytes=int(re.findall(r'input=(\d+)',log)[-1]))
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        rows=list(pool.map(run,baseline.items()))
    save(after/'build/control.tsv',rows)
    print('PASS',len(rows),'exact images and answer sets,',sum(r['stepsAfter'] for r in rows),'steps')

def digest(items):
    h=hashlib.sha256()
    for key,value in sorted(items.items()):
        for data in [key.encode(),value]:
            h.update(len(data).to_bytes(8,'big'))
            h.update(data)
    return h.hexdigest()

def record(root):
    rows=[]
    for goal,ref in table(here.parent/'requests/evidence/targets.tsv').items():
        data=(root/(goal+'.src')).read_bytes()
        assert hashlib.sha256(data).hexdigest()==ref['packetSHA256']
        n,_,answers=parse(data)
        assert n==goal
        rows.append(dict(goal=goal,sha256=digest(answers)))
    save(root/'answers.tsv',rows)

if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable assertions')
    if sys.argv[1]=='--record':record(Path(sys.argv[2]))
    else:control(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),int(sys.argv[3]))

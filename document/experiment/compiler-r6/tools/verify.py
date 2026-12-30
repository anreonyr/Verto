#!/usr/bin/env python3
"""Offline release verification. Every individual command and exit status is retained."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import platform
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
from threading import Lock
from time import monotonic
from common import ROOT,R5,RELEASE,SOURCE,FLAGS,require,digest,record
from meter import build_tools

R5_SUMMARY=R5/'logs/final/summary.json'
HISTORICAL={
    'delivery','handoff','baseline','guest','rebuild','measure','bootstrap-independent',
    'v15-original','history','core','compat','legacy','tree-reference','machine-reference',
    'rules','structures','tree_shapes','relations','positions-rules','positions-targets',
    'frontend','trees','maze-tree','maze-targets','decoder','machine','platform','mixed'
}
# A release gate names its actual evidence paths and the independently run commands.
GATES={
    'A1':('variants execution closed-structures','variants/v2/result.json execution/cases/dialect.json execution/v2/coverage.json'),
    'A2':('execution','execution/diff/differential.json execution/production/coverage.json execution/mutation/negative.json'),
    'A3':('rebuild history independent accounting','bootstrap/r6/g3.json independent/result.json measure/report.json'),
    'A4':('modules','modules/publication/publication.json'),
    'A5':('modules review','modules/locations.tsv modules/dependencies.json modules/dependencies.dot logs/review.json'),
    'A6':('modules variants runtime','modules/impacts.json variants/matrix.json runtime/targets/witness.json'),
    'R1':('runtime modules','runtime/heap/witness.json runtime/controls/result.json runtime/streams.json'),
    'R2':('runtime','runtime/sharing/witness.json runtime/sharing/first/events.csv runtime/sharing/cleared/default/events.csv runtime/controls/stale/result.json'),
    'R3':('runtime novel','runtime/sharing/witness.json novel/result.json'),
    'R4':('modules runtime','modules/graph/flow.json modules/graph/steps.txt runtime/heap/witness.json'),
    'R5':('runtime','runtime/service/results.json'),
    'R6':('accounting independent execution runtime','measure/g3/run.json independent/result.json execution/production/coverage.json runtime/heap/reclamation/run.json'),
    'T1':('variants runtime modules alignment align-growth cursors cursor-growth','runtime/targets/layout/Fields/addresses.json runtime/targets/default/Fields/addresses.json variants/layout/modules.diff alignment/result.json align-growth/result.json cursors/result.json cursor-growth/result.json'),
    'T2':('variants runtime novel','runtime/targets/registers/Walk/reuse.json runtime/targets/default/Walk/reuse.json variants/registers/modules.diff novel/result.json'),
    'T3':('variants runtime','runtime/service/results.json variants/buffer/modules.diff runtime/service/binary/buffer/service.csv'),
    'L1':('structures tree_shapes frontend tree-reference all-shapes declarations tables completion rule-walk field-order field-growth','field-order/result.json field-growth/result.json completion/result.json rule-walk/result.json tables/result.json declarations/result.json logs/structures.log logs/tree_shapes.log logs/frontend.log logs/all-shapes.json'),
    'L2':('relations positions-rules positions-targets trees trees-new trees-42 rules','logs/relations.log logs/positions-targets.log logs/positions-rules.log logs/trees.log'),
    'L3':('machine-reference decoder machine platform mixed machine-new platform-new mixed-new platform-42 llvm','logs/decoder.json logs/machine.json logs/platform.json logs/mixed.log logs/llvm.json'),
    'L4':('maze-tree maze-targets novel','logs/maze-tree.log logs/maze-targets.log novel/result.json'),
    'L5':('history compatibility original-programs legacy','history/logs/summary.json history/logs/v15-original.log compatibility/report.json original-programs/report.json logs/legacy.log'),
    'L6':('decoder machine platform mixed runtime novel frontend','runtime/controls/result.json logs/platform.json logs/decoder.json runtime/targets/witness.json')
}


def data(path):
    return json.loads(path.read_bytes())


def version(*args):
    return subprocess.check_output(args,text=True).splitlines()[0]


def new_seeds():
    base=set(data(R5_SUMMARY)['seeds'].values())|{42,5543721129}
    chosen={}
    for name in ['trees','machine','platform','mixed','novel']:
        while True:
            n=43+secrets.randbelow((1<<53)-43)
            if n not in base:
                chosen[name]=n
                base.add(n)
                break
    return chosen


class Verification:
    def __init__(self,args):
        self.started=monotonic()
        self.jobs=args.jobs
        os.chdir(ROOT)
        require(__debug__ and not os.environ.get('PYTHONOPTIMIZE'),'run with assertions enabled')
        (ROOT/'build').mkdir(exist_ok=True)
        if args.out:
            self.out=args.out.resolve()
            self.out.mkdir(parents=True)
        else:self.out=Path(tempfile.mkdtemp(prefix='verify-',dir=ROOT/'build'))
        print('Evidence',self.out,flush=True)
        self.logs=self.out/'logs'
        self.logs.mkdir()
        tmp=self.out/'temp'
        tmp.mkdir()
        for k in list(os.environ):
            if k.startswith('VERTO_'):del os.environ[k]
        os.environ.update(TMPDIR=str(tmp),PYTHONDONTWRITEBYTECODE='1')
        self.lock=Lock()
        self.orig=data(R5_SUMMARY)['seeds']|{'mixed':5543721129}
        self.seeds=data(args.replay)['seeds'] if args.replay else new_seeds()
        require(set(self.seeds)=={'trees','machine','platform','mixed','novel'}
                and all(type(v) is int and 43<=v<1<<53 for v in self.seeds.values())
                and all(self.seeds[k]!=v for k,v in self.orig.items()),'expected r6 replay file')
        self.chain=self.out/'bootstrap/r6'
        self.seed=self.out/'bootstrap/history/g3.elf'
        self.bin=self.out/'instruments'
        self.guest=self.bin/'guest'
        self.cc=self.chain/'g2.elf'
        self.variants=self.out/'variants'
        self.summary=dict(started_utc=datetime.now(timezone.utc).isoformat(),
            compiler_sha256=digest(RELEASE),source_sha256=digest(SOURCE),
            seeds=self.seeds,historical_seeds=self.orig,also_fixed_seed=42,
            build=dict(platform=platform.platform(),architecture=platform.machine(),python=platform.python_version(),
                       gcc=version('gcc','--version'),node=version('node','--version'),jobs=self.jobs),
            host='RV64I ELF64 Linux byte stream via offline Guest.c',
            target=['RV64I ELF64 Linux byte stream','RV64I ELF64 register and 4096-byte state window'],
            budget=5000000000,checks={},gates={k:dict(passed=False) for k in GATES},passed=False)
        self.save()

    def save(self):
        self.summary['elapsed_seconds']=round(monotonic()-self.started,3)
        tmp=self.out/'summary.tmp'
        record(tmp,self.summary)
        tmp.replace(self.out/'summary.json')

    def check(self,key,*cmd,cwd=ROOT):
        t=monotonic()
        argv=list(map(str,cmd))
        printable=shlex.join(argv).replace(str(self.out),'$RUN').replace(str(ROOT),'$ROOT')
        dest=self.logs/(key+'.log')
        with dest.open('wb') as out:
            p=subprocess.run(argv,cwd=cwd,stdout=out,stderr=subprocess.STDOUT)
        elapsed=round(monotonic()-t,3)
        with self.lock:
            require(key not in self.summary['checks'],'duplicate test',key)
            self.summary['checks'][key]=dict(command=printable,cwd=Path(cwd).relative_to(ROOT).as_posix(),
                seconds=elapsed,exit=p.returncode,log='logs/'+key+'.log',sha256=digest(dest))
            self.save()
        if p.returncode:
            tail=dest.read_bytes()[-1700:].decode(errors='replace')
            print('FAILED',key,tail,flush=True)
            raise RuntimeError(f'{key} exit {p.returncode}, see {dest}')
        print('PASS',key,elapsed,'seconds',flush=True)

    def history(self):
        self.check('history','sh','verify.sh','--out',self.out/'history','--replay','logs/final/summary.json',cwd=R5)
        report=data(self.out/'history/logs/summary.json')
        require(report['passed'] and report['profile']=='full' and set(report['checks'])==HISTORICAL
                and report['seeds']==data(R5_SUMMARY)['seeds'] and
                all(not r['exit'] for r in report['checks'].values()),'incomplete r5 replay')
        self.summary['frozen_count']=len(report['checks'])

    def regression(self):
        test=self.check
        def invoke(key,path,*args,cc=None):
            test(key,'python3',path,self.guest,cc or self.cc,*args,cwd=R5)
        test('tree-reference','python3','accept/tree_reference.py',cwd=R5)
        test('machine-reference','python3','accept/machine_cases.py','--self-test',cwd=R5)
        test('rules','sh','rules/test.sh',self.cc,cwd=R5)
        for name in ('structures','tree_shapes','relations'):
            invoke(name,f'accept/{name}.py')
        for folder in ('rules','targets'):
            invoke('positions-'+folder,'accept/positions.py',folder+'/Positions.vt')
        invoke('frontend','tests/frontend.py')
        test('declarations','python3','tools/declarations.py',self.out/'declarations',
             '--compiler',self.cc,'--vm',self.guest)
        test('tables','python3','tools/tables.py',self.out/'tables',
             '--compiler',self.cc,'--vm',self.guest)
        test('completion','python3','tools/completion.py',self.out/'completion',
             '--compiler',self.cc,'--vm',self.guest)
        test('rule-walk','python3','tools/rule_walk.py',self.out/'rule-walk',
             '--compiler',self.cc,'--vm',self.guest,'--instruments',self.bin)
        test('field-order','python3','tools/field_order.py',self.out/'field-order',
             '--compiler',self.cc,'--vm',self.guest)
        test('field-growth','python3','tools/field_growth.py',self.out/'field-growth',
             '--compiler',self.cc,'--vm',self.guest)
        for folder in ('tree','targets'):invoke('maze-'+folder,'accept/maze.py',folder+'/Maze.vt')
        invoke('decoder','tests/rvstate_test.py','--rounds',128,'--report',self.logs/'decoder.json')
        for suffix,seeds in [('',self.orig),('-new',self.seeds),('-42',{'trees':42,'platform':42})]:
            invoke('trees'+suffix,'tests/trees.py','--seed',seeds['trees'])
            invoke('platform'+suffix,'tests/state_cases.py','--seed',seeds['platform'],
                   '--rounds',64,'--report',self.logs/('platform'+suffix+'.json'))
            if suffix!='-42':
                invoke('machine'+suffix,'tests/machine.py','--seed',seeds['machine'],
                       '--rounds',128,'--report',self.logs/('machine'+suffix+'.json'))
                invoke('mixed'+suffix,'tests/mixed.py','--seed',seeds['mixed'])
        invoke('legacy','accept/legacy_suite.py')
        for label,group in [('compatibility','compat'),('original-programs','history')]:
            test(label,'python3','tools/legacy.py',group,self.out/label,'--compiler',self.cc,'--vm',self.guest)
        test('llvm','python3','tests/extra/differential.py',ROOT,'--compiler',self.cc,
             '--guest',self.guest,'--report',self.logs/'llvm.json')

        test('alignment','python3','tools/alignment.py',self.out/'alignment',
             '--compiler',self.cc,'--vm',self.guest)
        test('align-growth','python3','tools/align_growth.py',self.out/'align-growth',
             '--compiler',self.cc,'--vm',self.guest)
        test('cursors','python3','tools/cursors.py',self.out/'cursors',
             '--compiler',self.cc,'--vm',self.guest)
        test('cursor-growth','python3','tools/cursor_growth.py',self.out/'cursor-growth',
             '--compiler',self.cc,'--vm',self.guest)

    def targets(self):
        opts=['--vm',self.guest,'--compiler',self.cc]
        test=self.check
        test('variants','python3','tools/variants.py',self.variants,*opts,
             '--instruments',self.bin,'--jobs',self.jobs)
        test('closed-structures','python3','accept/structures.py',self.guest,self.variants/'v2/g3.elf',cwd=R5)
        test('novel','python3','tools/novel.py',self.out/'novel',self.variants,*opts,'--seed',self.seeds['novel'])
        test('runtime','python3','tools/runtime.py',self.out/'runtime',self.variants,*opts,
             '--instruments',self.bin)
        test('modules','python3','tools/modules.py',self.out/'modules',self.variants,*opts)


    def cost(self):
        self.check('accounting','python3','tools/account.py',self.out/'measure',self.chain,
                   '--vm',self.guest,'--seed',self.seed,'--instruments',self.bin,'--jobs',self.jobs)
        self.check('independent','python3','tools/independent.py',self.out/'independent',self.chain,
                   '--vm',self.guest,'--seed',self.seed)
        self.check('all-shapes','python3','tests/extra/all_shapes.py',ROOT,'--guest',self.guest,
                   '--compiler',self.cc,'--report',self.logs/'all-shapes.json','--jobs',self.jobs)

    def live(self):
        self.check('rebuild','sh','release/rebuild.sh',self.out/'bootstrap')
        require(self.cc.read_bytes()==RELEASE.read_bytes(),'wrong release')
        self.summary['r6_rebuilt']=digest(self.cc)
        with ThreadPoolExecutor(3 if self.jobs>1 else 1) as pool:
            work=[pool.submit(fn) for fn in [self.targets,self.cost,self.regression]]
            for f in as_completed(work):f.result()
        self.check('execution','python3','tools/execution.py',self.out/'execution',self.variants,
                   '--compiler',self.cc,'--vm',self.guest,'--instruments',self.bin,'--seed',self.seed,
                   '--existing-self',self.out/'measure/g3','--jobs',self.jobs)

    def totals(self):
        def confirm(test,*substrings):
            log=(self.logs/(test+'.log')).read_text(errors='replace')
            for term in substrings:require(term in log,'missing test output',test,term)
        for k in ('structures','closed-structures'):
            confirm(k,'42/42 valid programs passed','42/42 invalid programs rejected','0 failed, 0 inconclusive')
        confirm('tree_shapes','static inputs: 599')
        confirm('frontend','53 / 53 executions 112','44 / 44','128 literal and decimal pairs')
        confirm('relations','Copy 8 input cases','Indirect 8 input cases')
        confirm('rules','9216 encodings','14 rejected inputs','32 old and new address pairs')
        for folder in ('rules','targets'):
            confirm('positions-'+folder,'64 shape/equality probes','64 RV64I register transfers')
        for folder in ('tree','targets'):confirm('maze-'+folder,'1060 maze inputs','RRDDRRUURRDDRRUURR')
        confirm('decoder','1024 executions','18')
        confirm('legacy','174 checks, 0 failed')
        for suffix in ('','-new','-42'):
            confirm('trees'+suffix,'1038 four-tree inputs','530 non-byte Names')
            state=data(self.logs/('platform'+suffix+'.json'))
            require(state['executions']>=6470 and state['rejections']==90 and
                    state['compiler_sha256']==digest(self.cc),'state platform coverage',suffix)
            if suffix=='-42':continue
            machine=data(self.logs/('machine'+suffix+'.json'))
            require(machine['executions']==2244 and not machine['failures'] and
                    machine['seeds'][0]==[42,4] and len(machine['cases'])==19,'machine coverage')
            confirm('mixed'+suffix,'151 sources, 2056 executions')
        confirm('all-shapes','34491 canonical static trees')
        require(data(self.logs/'llvm.json')['counts']['runs']==10770,'incomplete independent decoding')
        require(sum(row['trees'] for row in data(self.logs/'all-shapes.json')['batches'])==34491,
                'incomplete static shapes')
        old=data(self.out/'compatibility/report.json')['totals']
        previous=data(self.out/'original-programs/report.json')['totals']
        require((old['accepted'],old['rejected'],old['executions'])==(101,46,127) and
                (previous['accepted'],previous['executions'])==(12,129),'history coverage')
        for name in ['independent','modules','novel','runtime','execution']:
            require(data(self.out/name/'result.json')['passed'],'incomplete suite',name)
        accounting=data(self.out/'measure/report.json')
        require(accounting['passed'] and all(len(g)==9 for g in accounting['programs'].values()),'accounting')
        self.summary['stable_cost']=accounting['delta']
        self.summary['resource_check']='measure/report.json'
        self.summary['self_build_time']=data(self.out/'measure/timing.json')['median']
        self.summary['checked_generations']=['g1','g2','g3','direct']
        self.summary['stable_hashes']={n:accounting['stages'][n]['output_sha256'] for n in ('g2','g3','direct')}
        require(len(GATES)==21 and all(not t['exit'] for t in self.summary['checks'].values()),'failing check')
        for key,(tests,files) in GATES.items():
            evidence={}
            for path in files.split():
                item=self.out/path
                require(item.is_file() and item.stat().st_size,'missing evidence',key,path)
                evidence[path]=digest(item)
            require(all(t in self.summary['checks'] for t in tests.split()),'unexecuted check',key)
            self.summary['gates'][key]=dict(passed=True,commands=tests.split(),evidence=evidence)

    def run(self):
        try:
            if (ROOT/'DELIVERY.sha256').is_file():
                self.check('manifest','sha256sum','--quiet','-c','DELIVERY.sha256')
            self.check('instruments','python3','tools/runners.py',self.bin)
            self.summary['runners']={p.name:digest(p) for p in sorted(self.bin.iterdir())}
            with ThreadPoolExecutor(2 if self.jobs>1 else 1) as pool:
                jobs=[pool.submit(fn) for fn in (self.history,self.live)]
                errors=[]
                for job in as_completed(jobs):
                    try:job.result()
                    except Exception as exc:errors.append(repr(exc))
                require(not errors,'failed subgroups',errors)
            self.check('timing','python3','tools/timing.py',self.out/'measure/timing.json','--vm',self.guest)
            self.check('review','python3','tools/review.py',self.out,self.logs/'review.json')
            self.totals()
            self.summary['passed']=True
        except Exception as exc:
            self.summary['error']=repr(exc)
            raise
        finally:
            self.save()
        print('PASS 21/21 r6 gates, resource checks and 28/28 frozen r5 checks',flush=True)
        print('Report',self.out/'summary.json',self.summary['elapsed_seconds'],'seconds',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,help='new folder, otherwise a new build/verify-... directory')
    parser.add_argument('--replay',type=Path,help='an r6 summary.json to repeat all additional seeds')
    parser.add_argument('--jobs',type=int,default=2,choices=(1,2,3,4),
                        help='parallelism within expensive groups, 1 serializes the r6 check groups')
    Verification(parser.parse_args()).run()

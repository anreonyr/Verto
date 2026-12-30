#!/usr/bin/env python3
"""Reconcile generation and sample costs with the VM that actually ran each program."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic
from common import ROOT,R5,GUEST,RELEASE,SOURCE,SEED,FLAGS,digest,require,record,run
from meter import directory,observe,hits,BASE
sys.path.append(str(R5/'tools'))
sys.path.append(str(R5/'baseline/check'))
from Allocation import positions
from rvstate import execute,parse_state,BASE as ADDR,RW
from measure import sample_accounting

GENERATIONS=('g1','g2','g3')
COST=('steps','allocated','peak','heap','stack','collections','size')
SAMPLES=[
    ('examples/Echo.vt',[(bytes(range(256)),bytes(range(256))),(b'',b''),(b'\xffV\0',b'\xffV\0')]),
    ('targets/Copy.vt',[(b'\0\xff',b'A\xff'),(b'AB',b'AB')]),
    ('targets/Indirect.vt',[(b'\xfe\0',b'\xfe\0'),(b'pQ',b'pQ')]),
    ('examples/Cells.vt',[(b'Tabc',b'NNYY'),(b'Pqp',b'qppq')]),
    ('examples/Methods.vt',[(b'AB',b'BD'),(b'sZ',b'ZD')]),
    ('tree/Maze.vt',[(R5/'targets/maze.txt',b'RRDDRRUURRDDRRUURR'),
                     (b'#####\n#S.E#\n#####\n',b'RR')]),
    ('targets/Maze.vt',[(R5/'targets/maze.txt',b'RRDDRRUURRDDRRUURR'),
                        (b'#####\n#S.E#\n#####\n',b'RR')]),
    ('targets/Swap.vt','examples/state.json'),
    ('examples/Pointer.vt','examples/pointers.json')
]


class Legacy:
    """Use the frozen site finder only after checking the executable kernel bytes."""
    def __init__(self,out,seed,bridge,vm):
        self.vm=vm
        self.base=seed
        src=(R5/'release/Verto.vt').read_text()
        old=seed.read_bytes()
        sites=positions(src,old)
        later=bridge.read_bytes()
        end=int(re.search(r'SITE_END (\d+)u',sites)[1])
        start=int.from_bytes(old[24:32],'little')-BASE
        require(sites==positions(src,later) and old[start:end]==later[start:end]
                and start<end and not old[272:276]==b'VR6\1','historical kernel mismatch')
        self.signature=dict(start=start,end=end,kernel_sha256=digest(old[start:end]),
                    locations_sha256=digest(sites.encode()),reference=digest(seed),bridge=digest(bridge))
        (out/'Sites.h').write_text(sites)
        self.bin=out/'sample-account'
        self.signature['observer']=sample_accounting(out)
        record(out/'frozen.json',self.signature)

    def observe(self,compiler,data,out,normal=None):
        out.mkdir(exist_ok=True,parents=True)
        t=monotonic()
        actual,stmt=normal if normal else run(compiler,data,vm=self.vm)
        wall=monotonic()-t
        t=monotonic()
        raw=data.read_bytes() if isinstance(data,Path) else data
        proc=subprocess.run([self.bin,compiler],input=raw,capture_output=True,timeout=620)
        require(proc.returncode==0 and proc.stdout==actual,'historical observer disagrees',
                str(compiler),proc.stderr[:120])
        stat=json.loads(proc.stderr)
        require(stmt['status']==0 and stmt['marker']==-1 and all(stat[k]==stmt[k] for k in
                ['steps','size','stack','heap']),'historical common counters differ')
        totals=Counter()
        for row in stat.pop('sites'):
            totals.update({k:row[k] for k in ('slots','fresh','reused','freed','liveAtExit','atPeak','printed')})
        require(totals['slots']==totals['fresh']+totals['reused']==totals['freed']+totals['liveAtExit']
                and stat['allocated']==totals['slots']*32 and stat['peak']==totals['atPeak']*32
                and stat['heap']==totals['fresh']*32 and stat['size']==len(actual)==
                totals['printed']+stat['imagePrints']+stat['ramPrints'],'historical accounting')
        (out/'allocation.json.gz').write_bytes(gzip.compress(proc.stderr,mtime=0))
        stat.update(elf_sha256=digest(compiler),input_sha256=digest(raw),input_bytes=len(raw),
                    output_sha256=digest(actual),image_bytes=compiler.stat().st_size,
                    guest=stmt,status=0,claims=totals['slots'],live=totals['liveAtExit'],
                    released=totals['freed'],fresh=totals['fresh'],reused=totals['reused'],
                    normal_seconds=None if normal else round(wall,4),
                    observer_seconds=round(monotonic()-t,4),raw_sha256=digest(proc.stderr),
                    kernel='r5',totals=dict(totals))
        record(out/'run.json',stat)
        return actual,stat


def state(image,initial,index):
    init=R5/initial
    regs,memory,addr,length=parse_state(json.loads(init.read_bytes()))
    pointer=initial.endswith('pointers.json')
    if index:
        regs[5],regs[6]=0x13579bdf2468ace0,0xfacedccbef012345
        if pointer:
            regs[9],regs[15]=ADDR+16,ADDR
            memory=bytes((i*13+19)&255 for i in range(4096))
    if pointer:
        load=lambda ptr:int.from_bytes(memory[ptr-RW:ptr-RW+8],'little')
        want={5:load(regs[9]),6:load(regs[15]),9:regs[15]}
        wanted_loads=[regs[9],regs[15]]
    else:
        want={5:regs[6],6:regs[5]}
        wanted_loads=[]
    want.update({28:want[5],29:want[6],30:5,31:6})
    clean=execute(image,regs,memory,trace=False)
    traced=execute(image,regs,memory,trace=True)
    traffic=[(a['access'],a['address'],a['width']) for a in traced.trace if 'access' in a]
    require((clean.status,clean.steps,clean.regs,clean.memory)==
            (traced.status,traced.steps,traced.regs,traced.memory),'state trace disagreement')
    require(clean.status==0 and memory==clean.memory and all(clean.regs[k]==v for k,v in want.items())
            and all(clean.regs[i]==regs[i] for i in (2,7,8)) and
            traffic==[('read',v,8) for v in wanted_loads],'incorrect state result',initial,index,traffic)
    return dict(kind='state',image_sha256=digest(image),image_bytes=len(image),initial=initial,
                initial_file_sha256=digest(init),modified=bool(index),initial_registers=regs,
                initial_ram_sha256=digest(memory),expected_registers=want,expected_reads=wanted_loads,
                memory_sha256=digest(clean.memory),accounting='no stream heap or stack in state ABI',
                **traced.packet(addr,length))


def snapshot(m):
    return {key:m[key] for key in (*COST,'elf_sha256','input_sha256','input_bytes','output_sha256',
            'image_bytes','status','claims','fresh','released','live','reused','normal_seconds','observer_seconds')}


class Accountant:
    def __init__(self,out,chain,seed,vm,instruments):
        self.out,self.chain,self.vm,self.tools=out,chain,vm,instruments
        out.mkdir(parents=True)
        self.src=chain/'Verto.vt'
        self.files={name:chain/(name+'.elf') for name in GENERATIONS}
        self.files.update(r5=seed,release=RELEASE,direct=chain/'direct.elf')
        require(digest(seed)==digest(SEED) and self.src.read_bytes()==SOURCE.read_bytes() and
                self.files['g2'].read_bytes()==self.files['g3'].read_bytes()==RELEASE.read_bytes()
                ==self.files['direct'].read_bytes()!=self.files['g1'].read_bytes(),'build intake')
        self.previous=Legacy(out,seed,self.files['g1'],vm)
        self.reference=json.loads((R5/'logs/final/bootstrap.json').read_bytes())['stages']['g3']

    def measure(self,compiler,source,folder,normal=None,pcs=False):
        if compiler in ('r5','g1'):
            result,m=self.previous.observe(self.files[compiler],source,folder,normal)
        else:
            result,m=observe(self.files[compiler],source,folder,vm=self.vm,instruments=self.tools,
                             normal=normal,pcs=pcs)
            m['kernel']='r6'
        return result,m

    def stage(self,spec):
        name,cc=spec
        ordinary=(self.files[name].read_bytes(),json.loads((self.chain/(name+'.json')).read_bytes()))
        target,m=self.measure(cc,self.src,self.out/name,ordinary,pcs=name=='g3')
        m['compiler']=cc
        m['normal_seconds']=int((self.chain/(name+'.ns')).read_text())/1e9
        m['result_kernel']='r5' if name=='g1' else 'r6'
        if name!='g1':directory(target)
        if name in ['g3','direct']:
            require(all(hits(m,k)>0 for k in ['ConstructPair','FromFree','Sweep','OpenDelay',
                     'RestoreDelay','Release','SlotReady','NewSuspension']) and m['published']>0
                    and m['generations_read_after_gc']>0,'new runtime or collector unused')
        record(self.out/name/'run.json',m)
        print('PASS generation',name,cc,'kernel',m['kernel'],*(m[k] for k in COST),flush=True)
        return name,m

    def examples(self,cc):
        results={}
        for index,(name,inputs) in enumerate(SAMPLES):
            folder=self.out/'samples'/cc/str(index)
            path=R5/name
            code,comp=self.measure(cc,path,folder/'compile')
            require(code[:7]==b'\x7fELF\2\1\1' and code!=self.files[cc].read_bytes(),'sample',name)
            elf=folder/'sample.elf'
            elf.write_bytes(code)
            result=dict(program=name,compile=snapshot(comp),kernel=comp['kernel'],runs=[])
            if isinstance(inputs,str):
                result['runs']=[state(code,inputs,i) for i in range(2)]
            else:
                directory(code)
                for n,(raw,want) in enumerate(inputs):
                    buf=raw.read_bytes() if isinstance(raw,Path) else raw
                    value,m=observe(elf,buf,folder/('run'+str(n)),vm=self.vm,instruments=self.tools,expected=want)
                    result['runs'].append(dict(kind='stream',input_hex=buf.hex(),expected_hex=want.hex(),
                                               actual_hex=value.hex(),**snapshot(m)))
            results[name]=result
            record(folder/'case.json',result)
        print('PASS',cc,len(results),'independent programs,',
              sum(len(v['runs']) for v in results.values()),'runs',flush=True)
        return cc,results

    def verify(self,jobs):
        plans=[('g1','r5'),('g2','g1'),('g3','g2'),('direct','release')]
        with ThreadPoolExecutor(jobs) as pool:
            stages=dict(pool.map(self.stage,plans))
            groups=dict(pool.map(self.examples,GENERATIONS))
        require(all(stages['g3'][k]==stages['direct'][k] for k in (*COST,'claims','live','published',
                    'released','input_nodes','output_sha256')),'costs changed despite identical ELF')
        for name in groups['g1']:
            entries=[groups[g][name] for g in GENERATIONS]
            require(len(set(item['compile']['output_sha256'] for item in entries))==1,
                    'different sample code',name)
            def signature(entry):
                return [{k:v for k,v in case.items() if k not in ('observer_seconds','normal_seconds')}
                        for case in entry['runs']]
            require(signature(entries[0])==signature(entries[1])==signature(entries[2]),
                    'sample observation changed',name)
        delta={k:dict(before=self.reference[k],after=stages['g3'][k],
                      delta=stages['g3'][k]-self.reference[k],
                      percent=round(100*(stages['g3'][k]/self.reference[k]-1),3)) for k in COST}
        report=dict(passed=True,config='RV64I ELF64 Linux stream default, 32-byte slots',
                    build_driver='tools/bootstrap.sh',budget=5000000000,frozen=self.previous.signature,
                    stages=stages,programs=groups,delta=delta)
        record(self.out/'report.json',report)
        print('PASS 27 compilations and all corresponding sample executions',flush=True)
        return report


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('chain',type=Path)
    ap.add_argument('--seed',type=Path,default=SEED)
    ap.add_argument('--vm',type=Path,default=GUEST)
    ap.add_argument('--instruments',type=Path,default=ROOT/'build')
    ap.add_argument('--jobs',type=int,default=2)
    a=ap.parse_args()
    Accountant(*(p.resolve() for p in (a.out,a.chain,a.seed,a.vm,a.instruments))).verify(a.jobs)

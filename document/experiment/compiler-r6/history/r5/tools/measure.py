#!/usr/bin/env python3
"""Replay a shell seed chain under the original, accounting RV64I observer.

The shell builder already ran each stage normally. This program accepts the
observations only when both outputs and common counters agree. It makes no
edits to compiler input and emits no instructions.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess
import sys

from core import ROOT, FLAGS, fixed_core, require, digest
from rvstate import execute, parse_state, BASE
from Allocation import positions

CHAIN = [
    ('bridge','v15','work/Bridge.vt'),
    ('work','bridge','work/Verto.vt'),
    ('tree','work','tree/Verto.vt'),
    ('pages','tree','bridge/Pages.vt'),
    ('r3-again','pages','tree/Verto.vt'),
    ('g1','pages','release/Verto.vt'),
    ('g2','g1','release/Verto.vt'),
    ('g3','g2','release/Verto.vt'),
]


def kernel(src):
    return src.split(b'Kernel ~ => (',1)[1].split(b'// 6d   Image',1)[0]


def run(vm,elf,data):
    p=subprocess.run([vm,elf],input=data,capture_output=True,timeout=600)
    require(p.returncode==0,vm.name,elf.name,p.returncode,p.stderr[:250])
    stats=json.loads(p.stderr)
    require(stats.get('status',0)==0 and stats['size']==len(p.stdout) and stats['steps']>0,vm.name,stats.keys())
    return p.stdout,stats,p.stderr


def sample_accounting(out):
    # A small stream program can return a list with nodes outside its
    # heap. Allocation.c counts only heap-backed Print,Write
    # loads. Count the other addresses independently, retaining the
    # original output-length invariant and all slot-balance checks.
    c=(ROOT/'baseline/check/Allocation.c').read_text()
    def replace(old,new):
        nonlocal c
        require(c.count(old)==1,'unknown observer',old)
        c=c.replace(old,new)
    replace('static uint64_t take;', 'static uint64_t take, imagePrints, ramPrints;')
    replace('if(p>=HEAP){','if(p<HEAP&&i*4==SITE_PRINT){if(p<RW)++imagePrints;else ++ramPrints;} if(p>=HEAP){')
    replace('if(printed!=out)', 'if(printed+imagePrints+ramPrints!=out)')
    replace(r'fprintf(stderr,"]}\n");',
            r'fprintf(stderr,"],\"imagePrints\":%"PRIu64",\"ramPrints\":%"PRIu64"}\n",imagePrints,ramPrints);')
    path=out/'Sample.c'
    path.write_text(c)
    subprocess.run(['gcc',*FLAGS,'-I',out,path,'-o',out/'sample-account'],check=True)
    return digest(c.encode())


class Observer:
    def __init__(self,args):
        self.chain=args.chain.resolve()
        self.vm=self.chain/'guest'
        self.base=ROOT/'baseline/Verto.elf'
        self.inputs={'v15':ROOT/'baseline/Verto.vt'}
        self.files={'v15':self.base}
        for label,prior,source in CHAIN:
            self.inputs[label]=ROOT/source
            self.files[label]=self.chain/(label+'.elf')
        self.reference=self.inputs['v15'].read_bytes()
        self.sites=positions(self.reference.decode(),self.base.read_bytes())
        self.account=self.chain/'account'
        (self.chain/'Sites.h').write_text(self.sites)
        subprocess.run(['gcc',*FLAGS,'-I',self.chain,ROOT/'baseline/check/Allocation.c','-o',self.account],check=True)
        self.sampler_hash=sample_accounting(self.chain)
        self.raw=args.raw
        if self.raw: self.raw.mkdir(exist_ok=True,parents=True)

    def check_sites(self,elf,source):
        data=elf.read_bytes()
        require(kernel(source)==kernel(self.reference),'kernel changed',elf)
        require(positions(source.decode(),data)==self.sites,'kernel offsets changed',elf)

    def log(self,label,elf,source):
        data=source.read_bytes()
        return self.observe(label,elf,data,
                            (self.files[label].read_bytes(),json.loads((self.chain/(label+'.json')).read_bytes())),
                            keep=True)[1]

    def observe(self,label,elf,data,expected=None,keep=False):
        if expected is None:
            output,stats,_=run(self.vm,elf,data)
        else:
            output,stats=expected
        observer=self.chain/'sample-account' if label.endswith('-run') else self.account
        actual,observed,raw=run(observer,elf,data)
        require(actual==output,label,'changed program output')
        require(stats['status']==0 and stats['marker']==-1 and
                all(stats[k]==observed[k] for k in ['steps','size','heap','stack']),label,'counter mismatch')
        sites=observed.pop('sites')
        sums=Counter()
        for row in sites:
            sums.update({k:row[k] for k in ('slots','fresh','reused','freed','liveAtExit','atPeak','printed')})
        require(sums['slots']*32==observed['allocated'] and sums['atPeak']*32==observed['peak'] and
                sums['printed']+observed.get('imagePrints',0)+observed.get('ramPrints',0)==observed['size'] and sums['fresh']*32==observed['heap'] and
                sums['slots']==sums['fresh']+sums['reused']==sums['freed']+sums['liveAtExit'],label,'bad totals')
        detail=dict(status=0,marker=-1,image_sha256=digest(elf.read_bytes()),input_sha256=digest(data),
                    output_sha256=digest(output),input_bytes=len(data),**observed,
                    allocation_sites=len(sites),totals=dict(sums),raw_sha256=digest(raw))
        if self.raw and keep:
            (self.raw/(label+'.json.gz')).write_bytes(gzip.compress(raw,compresslevel=5,mtime=0))
        return actual,detail

    def stage(self,spec):
        label,prior,source=spec
        self.check_sites(self.files[label],self.inputs[label].read_bytes())
        event=self.log(label,self.files[prior],self.inputs[label])
        event.update(compiler=prior,source=source)
        print('PASS', label, 'steps allocated peak heap stack size',
              *(event[k] for k in ['steps','allocated','peak','heap','stack','size']),flush=True)
        return label,event

    def independent(self,stage):
        files=[
            ('examples/Echo.vt',bytes(range(256)),bytes(range(256))),
            ('targets/Copy.vt',b'\0\xff',b'A\xff'),
            ('targets/Indirect.vt',b'\xfe\x00',b'\xfe\x00'),
            ('examples/Cells.vt',b'Tabc',b'NNYY'),
            ('examples/Methods.vt',b'AB',b'BD'),
            ('tree/Maze.vt',(ROOT/'targets/maze.txt').read_bytes(),b'RRDDRRUURRDDRRUURR'),
            ('targets/Maze.vt',(ROOT/'targets/maze.txt').read_bytes(),b'RRDDRRUURRDDRRUURR'),
            ('targets/Swap.vt','examples/state.json',{5:0xfedcba9876543210,6:0x0123456789abcdef,30:5,31:6}),
            ('examples/Pointer.vt','examples/pointers.json',
             {5:0x7766554433221100,6:0xffeeddccbbaa9988,9:BASE+8,30:5,31:6}),
        ]
        results={}
        for n,(src,inp,want) in enumerate(files):
            name=f'{stage}-sample{n}'
            elf=self.chain/(name+'.elf')
            image,comp=self.observe(name,self.files[stage],(ROOT/src).read_bytes())
            require(image!=self.files[stage].read_bytes() and image[:4]==b'\x7fELF',src,'invalid sample')
            elf.write_bytes(image)
            if type(inp) is str:
                init=(ROOT/inp).read_bytes()
                r,m,addr,length=parse_state(json.loads(init))
                out=execute(image,r,m,trace=True)
                require(out.status==0 and out.memory==m and out.regs[2]==r[2] and out.regs[7]==r[7] and
                        all(out.regs[i]==v for i,v in want.items()) and out.regs[28:30]==out.regs[5:7],src,'bad state')
                result=dict(kind='state',image_sha256=digest(image),initial=inp,input_sha256=digest(init),
                            **out.packet(addr,length))
            else:
                self.check_sites(elf,self.reference)
                value,result=self.observe(name+'-run',elf,inp)
                require(value==want,src,'bad sample',value[:40])
                result['kind']='stream'
            results[src]={'compile':comp,'run':result}
        print('PASS',stage,'built and ran',len(results),'independent programs',flush=True)
        return stage,results


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('chain',type=Path,help='completed directory from release/rebuild.sh')
    ap.add_argument('--report',type=Path,required=True)
    ap.add_argument('--raw',type=Path,help='optional directory for raw compressed observer logs')
    ap.add_argument('--jobs',type=int,default=2)
    a=ap.parse_args()
    obs=Observer(a)
    dist=(ROOT/'release/Verto.elf').read_bytes()
    generations=['g1','g2','g3']
    for stage,reference in [('work','work'),('tree','tree'),('r3-again','tree')]:
        require(obs.files[stage].read_bytes()==(ROOT/reference/'Verto.elf').read_bytes(),stage,'changed historical image')
    for stage in generations:
        require(obs.files[stage].read_bytes()==dist,stage,'not the release')
    report=dict(core=fixed_core(),kernel_sha256=digest(kernel(obs.reference)),
                guest_sha256=digest((ROOT/'work/Guest.c').read_bytes()),
                observer_sha256=digest((ROOT/'baseline/check/Allocation.c').read_bytes()),
                sample_observer_sha256=obs.sampler_hash,offsets_sha256=digest(obs.sites.encode()),seed_sha256=digest(obs.base.read_bytes()),
                release_sha256=digest(dist))
    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        report['stages']=dict(pool.map(obs.stage,CHAIN))
        examples=dict(pool.map(obs.independent,generations))
    require(examples['g1']==examples['g2']==examples['g3'],'non-identical program compilation or execution')
    report['programs']=examples
    report['passed']=True
    a.report.write_text(json.dumps(report,indent=2)+'\n')
    print('PASS normal and accounting runs agree. Three identical compilers and sample results.')


if __name__=='__main__':
    main()

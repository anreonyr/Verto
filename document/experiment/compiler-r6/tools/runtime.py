#!/usr/bin/env python3
"""Run the real stream targets and state programs, including negative controls."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import struct
import subprocess
import sys
from common import ROOT,R5,GUEST,RELEASE,SOURCE,compile_file,require,digest,record,run
from meter import observe,directory,load_csv,hits,HEAP
import trajectory
import service

sys.path.append(str(R5/'tools'))
from rvstate import BASE as WINDOW_BASE, RW, execute
from core import pc_observer

FIXTURES=ROOT/'tests/runtime'


class Suite:
    def __init__(self,out,config,compiler=RELEASE,vm=GUEST,instruments=ROOT/'build'):
        self.out,self.config,self.compiler,self.vm,self.instruments=out,config,compiler,vm,instruments
        self.index={}
        self.cases=[]
        self.results={}
        self.out.mkdir(parents=True)

    def cc(self,name):
        return self.compiler if name=='default' else self.config/name/'cc.elf'

    def program(self,name,target='default'):
        key=target+'/'+name
        dest=self.out/'images'/(key+'.elf')
        if key in self.index:return dest
        src=R5/'examples/Echo.vt' if name=='Echo' else FIXTURES/(name+'.vt')
        dest.parent.mkdir(parents=True,exist_ok=True)
        info=compile_file(self.cc(target),src,dest,vm=self.vm)
        info['file']=src.relative_to(ROOT).as_posix()
        if name not in ('Versions','NoRead'):
            info['directory']=directory(dest.read_bytes())
        if target in ('layout','registers','buffer','v2'):
            # The first compiler still runs on the default ABI. Recheck
            # every program with the stable compiler on its own target.
            stable=self.config/target/'g3.elf'
            _,stats=run(stable,src,vm=self.instruments/'buffer' if target=='buffer' else self.vm,
                        expect=dest.read_bytes())
            info['on_target']=dict(compiler=digest(stable),guest=stats)
        self.index[key]=info
        record(self.out/'images/index.json',self.index)
        return dest

    def check(self,elf,inp,folder,want,status=0,**options):
        out,m=observe(elf,inp,folder,vm=self.vm,instruments=self.instruments,
                      expected=want,status=status,**options)
        data=inp.read_bytes() if isinstance(inp,Path) else inp
        result=dict(case=folder.relative_to(self.out).as_posix(),elf=elf.relative_to(self.out).as_posix(),
                    input_bytes=len(data),input_sha256=digest(data),expected=digest(want),
                    actual=digest(out),expected_status=status,status=m['status'],
                    steps=m['steps'],collections=m['collections'],counts_match=True)
        if len(data)<=256:result['input_hex']=data.hex()
        if len(want)<=256:result['expected_hex']=want.hex()
        if len(out)<=256:result['output_hex']=out.hex()
        self.cases.append(result)
        record(self.out/'streams.json',self.cases)
        return out,m

    def run(self):
        self.results['service']=len(service.check(self))
        self.results['heap']=heap(self)
        self.results['observation']=observation(self)
        self.results['targets']=targets(self)
        self.results['controls']=controls(self)
        self.results.update(passed=True,programs=len(self.index),executions=len(self.cases))
        record(self.out/'result.json',self.results)
        return self.results


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('variants',type=Path)
    ap.add_argument('--compiler',type=Path,default=RELEASE)
    ap.add_argument('--vm',type=Path,default=GUEST)
    ap.add_argument('--instruments',type=Path,default=ROOT/'build')
    a=ap.parse_args()
    return Suite(*(p.resolve() for p in [a.out,a.variants,a.compiler,a.vm,a.instruments])).run()


def heap(s):
    root=s.out/'heap'
    data={}
    for target in ['default','small']:
        program=s.program('FreeList',target)
        for which,inp,expected in [('empty',b'',b'E'),('ab',b'AB',b'AAB'),('ba',b'BA',b'BBA')]:
            f=root/target/which
            _,m=s.check(program,inp,f,expected,audit=True,trace=True)
            if target=='small' and not inp:
                require(m['reused']==m['released']==1 and m['collections']>=2,'single slot')
                events=load_csv(f/'events.csv')
                one=next(a for a in events if a['event']=='take')
                require(one['kind']==0,'single-slot successor not empty',one)
                data['singleton']=one
    wrong=(FIXTURES/'FreeList.vt').read_bytes()
    require(wrong.count(b'[slot, NextFree] next')==1,'test changed')
    wrong=wrong.replace(b'[slot, NextFree] next',b'[next, NextFree] next')
    (root/'wrong.vt').write_bytes(wrong)
    elf=root/'wrong.elf'
    data['wrong_owner']=compile_file(s.compiler,wrong,elf,vm=s.vm)
    s.check(elf,b'AB',root/'wrong-owner',b'',1,audit=True)
    test=s.program('Echo','small')
    _,empty=s.check(test,b'',root/'no-input',b'',trace=True)
    require(empty['claims']==0 and hits(empty,'RuntimeEntry')==1,'startup allocation')
    _,m=s.check(test,b'\0',root/'first',b'\0',trace=True,audit=True)
    events=load_csv(root/'first/events.csv')
    require(events[0]['event']=='claim' and events[0]['slot']==HEAP and m['claims']==m['fresh']==1
            and not m['collections'] and not hits(m,'FromFree'),'cold start')
    data['first']=events[0]
    _,m=s.check(test,bytes(range(129)),root/'growth',bytes(range(129)),audit=True)
    require(m['reused']==m['released']==0 and m['collections']==hits(m,'GrowRegion')>0
            and m['fresh']==129 and m['survivors']>0,'rooted growth')
    for name in ['Reverse','DoubleReverse']:
        seq=bytes(range(128))
        _,m=s.check(s.program(name,'small'),seq,root/name,
                    seq[::-1] if name=='Reverse' else seq,audit=True)
        require(m['collections'] and m['survivors'],'no collection',name)
    # At 128 the collector grows just before the old list dies. At 100
    # the next full scan crosses that lifetime and must recycle its nodes.
    seq=bytes(range(100))
    _,m=s.check(s.program('DoubleReverse','small'),seq,root/'reversed-reuse',seq,audit=True)
    require(m['reused']>0 and m['released']>=100,'unreachable list retained')
    for n in (8,20):
        _,m=s.check(s.program('Walk','tight'),b'x'*n,root/('walk-'+str(n)),b'OK',audit=True)
        require(m['reused']>0 and m['released']>0 and m['heap']==1024,'failed tight walk')
    for n in (32,33):
        _,m=s.check(s.program('Echo','tight'),b'x'*n,root/('limit-'+str(n)),
                    b'x'*n if n==32 else b'',int(n>32),audit=True,trace=True)
        require(m['heap']==1024 and m['live']==32 and m['collections']==hits(m,'AllocationFailure')==
                hits(m,'GrowRegion')==n-32 and m['steps']<4000,'retry/exhaustion error',m['steps'])
    _,m=s.check(s.program('Echo','zero'),b'',root/'no-space',b'',1,trace=True)
    require(not m['claims'] and not m['collections'] and hits(m,'AllocationFailure')==1
            and not m['read_calls'],'failed to reject initial arena')
    elf=s.program('Walk','small')
    f=root/'reclamation'
    _,m=s.check(elf,bytes(range(32)),f,b'OK',audit=True,trace=True,pcs=True)
    data['reclaimed']=trajectory.transfer(elf.read_bytes(),f)
    require(m['reused']>100 and m['survivors'] and m['collections']>2,'multi-slot recycling')
    witness=data['reclaimed']['Pair']
    events=load_csv(f/'events.csv')
    slot=witness['old_head']
    seq=witness['step']
    released=[a for a in events if a['step']<seq and a['event']=='release' and a['slot']==slot][-1]
    expected=['take','claim','construct']
    acquired=[a for a in events if a['step']>=seq and a['slot']==slot][:3]
    require([a['event'] for a in acquired]==expected and acquired[0]['step']==seq and
            acquired[0]['kind']==witness['new_head'] and acquired[0]['generation']==released['generation'] and
            acquired[1]['generation']==acquired[2]['generation']>released['generation'] and
            acquired[2]['kind']==directory(elf.read_bytes())['tags']['Pair'],'reclamation trace')
    data['reused_lifetime']=[released]+acquired
    ns=[0,1,32769]
    folders=[]
    elf=s.program('Walk')
    for n in ns:
        f=root/('loop-'+str(n))
        folders.append(f)
        _,metrics=s.check(elf,b'w'*n,f,b'OK',pcs=True,trace=n<2)
        require(metrics['published']==n,'one observation per step')
    data['loop']=trajectory.loop(elf.read_bytes(),folders,ns)
    record(root/'witness.json',data)
    print('PASS R1/R4',m['reused'],'multi-slot reuses, live backwards JAL',data['loop'],flush=True)
    return data


def observation(s):
    root=s.out/'sharing'
    images={}
    j=s.program('Sharing','small')
    f=root/'first'
    _,m=s.check(j,b'abcdefgh'*4,f,b'LRLR',audit=True,trace=True)
    events=load_csv(f/'events.csv')
    data=directory(j.read_bytes())
    later=next(a for a in events if a['event']=='construct' and a['kind']==data['tags']['Delay'])
    readers=[a for a in events if (a['slot'],a['generation'])==(later['slot'],later['generation'])]
    events=[a['event'] for a in readers]
    require(events[:7]==['claim','construct','force','install','published','restore','reobserve']
            and events.count('force')==events.count('published')==1,'bad reader sequence',events)
    before,after=readers[4],readers[6]
    require(after['collection']>before['collection'] and all(before[k]==after[k] for k in
             ['kind','slot','generation','head','tail']) and before['kind']==data['tags']['Pair']
             and m['generations_read_after_gc']>=1,'shared value changed')
    images['one_delay']=readers
    _,fail=s.check(j,b'',root/'failure',b'',1,audit=True,trace=True)
    require(fail['published']==0 and hits(fail,'OpenDelay')==1,'failure was not selected')
    # Identify the faulty callee by its executed address on the failing run.
    j=s.program('Unobserved')
    issued={}
    for which,want in [('F',b''),('S',b'S'),('D',b'Y'),('W',b'N')]:
        f=root/which
        _,m=s.check(j,which.encode(),f,want,int(which=='F'),audit=True,pcs=True)
        timeline=load_csv(f/'events.csv')
        if which=='F':
            fault=[t for t in timeline if t['event']=='force'][-1]['tail']
            require(hits(m,'OpenDelay')>m['published'],'fault completed')
        calls=[a for a in timeline if a['tail']==fault and a['kind']==data['tags']['Delay']]
        how_many=trajectory.counts(f)[(fault-trajectory.BASE)//4]
        require(sum(v['event']=='construct' for v in calls)==1 and
                sum(v['event']=='force' for v in calls)==how_many==int(which=='F'),
                'discarded value forced or missed failure',which,calls)
        issued[which]=dict(entry=fault,events=calls,visits=how_many)
    images['fault']=issued
    # The former capture was observable through a failure probe even when
    # the value itself had already been published as Nil. Inspect both
    # logical fields with two different physical layouts.
    images['cleared']={}
    for target in ('default','layout'):
        program=s.program('Publish',target)
        tags=directory(program.read_bytes())['tags']
        folder=root/'cleared'/target
        s.check(program,b'A',folder,b'A',audit=True,trace=True)
        events=load_csv(folder/'events.csv')
        writes=[event for event in events if event['event']=='published']
        require([item['kind'] for item in writes]==[tags['Nil'],tags['Atom']] and
                not any(item['tail'] for item in writes) and not writes[0]['head']
                and writes[1]['head']==0x03000000+256*ord('A'),'stale capture',target,writes)
        for item in writes:
            older=[e for e in events if e['generation']==item['generation'] and e['event']=='install']
            require(len(older)==1 and older[0]['head'] and older[0]['tail'] and
                    older[0]['kind']==tags['Delay'] and older[0]['slot']==item['slot'],
                    'missing pending input before publication',item)
        images['cleared'][target]=writes
    for name in ('Versions','NoRead'):
        e=s.program(name)
        reports=[]
        for index,value in enumerate((0,0x9df5a1cc41720381,0xffffffffffffffff)):
            regs=list(range(32))
            regs[8]=WINDOW_BASE
            reg=9 if name=='Versions' else 6
            regs[reg]=value
            ptr=WINDOW_BASE+24-RW
            mem=bytes(range(256))*16
            saved=int.from_bytes(mem[ptr:ptr+8],'little')
            result=execute(e.read_bytes(),regs,mem,trace=True)
            traffic=[(a['access'],a['address'],a['width'],int(a['value'],16))
                     for a in result.trace if 'access' in a]
            required=[('write',WINDOW_BASE+24,8,value)]
            if name=='Versions':
                required=[('read',WINDOW_BASE+24,8,saved)]+required+[('read',WINDOW_BASE+24,8,value)]
                require(result.regs[5]==saved and result.regs[6]==value,'snapshot')
            require(result.status==0 and result.regs[7:9]==regs[7:9] and traffic==required
                    and result.memory==mem[:ptr]+value.to_bytes(8,'little')+mem[ptr+8:],
                    'unexpected machine traffic',name,traffic)
            reports.append(dict(registers=regs,ram_sha256=digest(mem),expected=required,
                                actual=result.packet(WINDOW_BASE,40)))
        images[name]=reports
    record(root/'witness.json',images)
    print('PASS R2/R3',later['generation'],'published in place, retained through GC, '
          'failed body entered only on F, six state executions',flush=True)
    return images


def targets(s):
    root=s.out/'targets'
    cases={}
    for plan in ('default','layout','registers','buffer'):
        groups={}
        for name,raw,want in [('Fields',b'ABxyz',b'BAABxyz'),
                              ('Sharing',b'abcdefgh'*2048,b'LRLR'),
                              ('Walk',b'X'*32769,b'OK')]:
            dest=root/plan/name
            e=s.program(name,plan)
            _,m=s.check(e,raw,dest,want,buffer=plan=='buffer',pcs=True,
                        trace=512 if name=='Walk' else name=='Fields',from_reuse=name=='Walk',
                        audit=name=='Fields')
            result={key:m[key] for key in ['status','elf_sha256','output_sha256','collections',
                      'reused','published','survivors','peak','heap','live','claims','stack']}
            if name=='Fields':
                result['trajectory']=trajectory.fields(e.read_bytes(),dest)
            elif name=='Walk':
                require(m['reused'] and m['collections'] and m['survivors'],'missing reclamation')
                result['reuse']=trajectory.transfer(e.read_bytes(),dest,mutated=plan=='registers')
            else:
                require(m['published']==2 and m['generations_read_after_gc']>=1
                        and m['reused']>0,'sharing not live across collection',plan)
            groups[name]=result
        cases[plan]=groups
    for name,default in cases['default'].items():
        hashes=set()
        for case in cases.values():
            v=case[name]
            hashes.add(v['elf_sha256'])
            for k in default.keys()-{'trajectory','reuse','elf_sha256'}:
                require(v[k]==default[k],'logical effect differs',name,k,v[k],default[k])
        require(len(hashes)==4,'target implementations indistinguishable',name)
    first=cases['default']['Fields']['trajectory']
    changed=cases['layout']['Fields']['trajectory']
    for key in ['writes','reads']:
        a,b=first[key][:2],changed[key][:2]
        require([t['address'] for t in a]==[t['address'] for t in reversed(b)] and
                [t['value'] for t in a]==[t['value'] for t in b] and
                all(l['word']!=r['word'] for l,r in zip(a,b)),'field substitution',key)
    for tag in ['Delay','Pair']:
        a,b=(cases[t]['Walk']['reuse'][tag] for t in ['default','registers'])
        require(a['slot']==b['free'] and a['free']==b['slot'] and a['copy_word']!=b['copy_word']
                and a['claimed']==b['claimed'] and a['new_head']==b['new_head'],'wrong ABI transfer')
    # One isolated insufficient resource set must affect compilation only.
    source=(R5/'examples/Echo.vt').read_bytes()
    diagnosis=b'E05 no free temporary register'
    _,failure=run(s.cc('low'),source,vm=s.vm,status=1,expect=b'')
    _,detail=run(s.cc('low'),b'\2'+source,vm=s.vm,expect=diagnosis)
    _,ok=run(s.compiler,b'\2'+source,vm=s.vm,expect=b'OK')
    cases['insufficient']=dict(ordinary=failure,requested=detail,diagnostic=diagnosis.decode(),positive=ok)
    record(root/'witness.json',cases)
    print('PASS A6/T1/T2/T3 executable layouts, register trajectories, copies, services and E05',flush=True)
    return cases


def controls(s):
    root=s.out/'controls'
    root.mkdir()
    raw=SOURCE.read_bytes()
    witness={'pc_observer':pc_observer(root),'negative':{}}
    marker=b'Cell { FirstFree Nothing },\n    Cell { Frontier ArenaBase }'
    label=b'Cell { [slot, SlotTag] PairTag }'
    fields=(b'Cell { [slot, FirstChild] head },\n    Cell { [slot, SecondChild] tail }')
    # Each entry is a mutation of a test copy only. All headers, instructions,
    # placement and image data still come from Verto, even for a negative case.
    mutations=[
        ('nil',marker,marker.replace(b'FirstFree Nothing',b'FirstFree NilValue')),
        ('frontier',marker,marker.replace(b'FirstFree Nothing',b'FirstFree ArenaBase')),
        ('unaligned',marker,b'Cell { FirstFree FollowingWord ArenaBase },\n    Cell { Frontier SlotAfter ArenaBase }'),
        ('early-kind',fields+b',\n    '+label,label+b',\n    '+fields),
        ('stale',b'When [EqualTo [ObservedTag, NilTag], [ClearDelayArgument]]',
                 b'When [EqualTo [ObservedTag, NilTag], [PublishKind]]')
    ]
    for name,before,after in mutations:
        require(raw.count(before)==1,'mutation no longer unique',name)
        changed=raw.replace(before,after)
        f=root/name
        f.mkdir()
        cc=f/'broken.elf'
        test=FIXTURES/'Publish.vt' if name=='stale' else R5/'examples/Echo.vt'
        e=f/(test.stem+'.elf')
        detail=dict(original=before.decode(),replacement=after.decode())
        detail['compiler']=compile_file(s.compiler,changed,cc,vm=s.vm)
        detail['program']=compile_file(cc,test,e,vm=s.vm)
        if name=='stale':
            _,stats=run(e,b'A',vm=s.vm,expect=b'A')
            p=subprocess.run([s.instruments/'observer',e],input=b'A',capture_output=True,timeout=30)
            require(p.returncode==125 and b'stale delay payload' in p.stderr,
                    'observer missed an obsolete capture',p.returncode,p.stderr[:100])
            detail.update(input='A',guest=stats,expected_output='A',monitor_exit=p.returncode,
                          monitor_error=p.stderr.decode().strip())
        elif name!='early-kind':
            _,stats=run(e,b'A',vm=s.vm,status=1,expect=b'')
            # The full auditor intentionally rejects a corrupt free list.
            # Use a second VM counting only dispatched PCs for this control.
            p=subprocess.run([root/'count',e],input=b'A',capture_output=True,timeout=30)
            row,_,visits=p.stderr.partition(b'\n')
            n=[v for v, in struct.iter_unpack('<Q',visits)]
            require(p.returncode==1 and not p.stdout and json.loads(row)==stats and sum(n)==stats['steps']
                    and len(visits)==e.stat().st_size*2,'mismatched raw counters')
            pcs=directory(e.read_bytes())['pc']
            counts={k:n[(v-trajectory.BASE)//4] for k,v in pcs.items()}
            require(counts['ClaimSlot']==counts['ServiceFailure']==1
                    and counts['SlotReady']==counts['FromFree']==counts['FromFrontier']==counts['Scan']==0,
                    'broken reference was used',counts)
            # The first load is checked in the positive path by transfer().
            require(n[(pcs['FromFree']-trajectory.BASE)//4+1]==0,'bad head dereferenced')
            (f/'pc.bin.gz').write_bytes(gzip.compress(visits,mtime=0))
            detail.update(input='A',expected_status=1,expected_output='',guest=stats,pc=counts)
        else:
            _,stats=run(e,b'AB',vm=s.vm,expect=b'AB')
            p=subprocess.run([s.instruments/'observer',e],input=b'AB',capture_output=True,timeout=30)
            require(p.returncode==125 and b'tag visible before payload' in p.stderr,
                    'observer accepted a premature publication',p.returncode,p.stderr[:100])
            detail.update(input='AB',guest=stats,expected_output='AB',monitor_exit=p.returncode,
                          monitor_error=p.stderr.decode().strip())
        witness['negative'][name]=detail
        record(f/'result.json',detail)
    # A trace directory cannot fabricate a second entry at the same PC.
    good=s.program('Echo').read_bytes()
    bad=root/'invalid-directory.elf'
    bad.write_bytes(good[:304]+good[296:304]+good[312:])
    _,ok=run(bad,b'Z',vm=s.vm,expect=b'Z')
    p=subprocess.run([s.instruments/'observer',bad],input=b'Z',capture_output=True,timeout=30)
    require(p.returncode==125 and b'aliased observer labels' in p.stderr,'false PC evidence')
    witness['negative']['bad-directory']=dict(input='Z',guest=ok,expected_output='Z',
        monitor_exit=p.returncode,monitor_error=p.stderr.decode().strip(),original=digest(good),mutant=digest(bad))
    record(root/'result.json',witness)
    print('PASS guard and observer controls: three invalid heads, stale payload, early tag, duplicate PC',flush=True)
    return witness


if __name__=='__main__':
    main()

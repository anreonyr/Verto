"""Cross-check the offline VM and the separate build with allocation/PC observation."""
from collections import Counter
import csv
import gzip
import json
import os
from pathlib import Path
import struct
import subprocess
from time import monotonic
from common import ROOT, GUEST, R5, FLAGS, require, digest, record, run

BASE=65536
HEAP=0x10000000
TRACE=struct.Struct('<34Q')
REGISTERS=('FirstFree ClaimedSlot CandidateSlot Frontier CurrentLimit AfterClaim ArenaBase StackTop '
           'CurrentValue OwnerHead DestinationNode ActiveArgument StreamCursor Offered Delivered ReaderReturn').split()
DIRECTORY=('ClaimSlot FromFree FromFrontier SlotReady Scan TraceObject Sweep Release LivingSlot '
           'AllocationFailure GrowRegion ConstructPair PairWithTail NewSuspension OpenDelay PublishPair '
           'PublishValue RestoreDelay InspectValue CompareValues CompareNodes WalkTree ReturnValue InputNext '
           'ValidateOutput ReadBytes ReadReply WriteBytes WriteReply Done ServiceFailure RuntimeEntry '
           'AdvanceSweep PushRoot ReturnPair InputEnd').split()
COMMON=['status','steps','size','heap','stack']


def qword(image,offset):
    return struct.unpack_from('<Q',image,offset)[0]


def directory(image):
    require(image[:6]==b'\x7fELF\x02\x01' and image[272:277]==b'VR6\x01\x20',
            'not a stream image',len(image))
    pcs={k:qword(image,296+8*i) for i,k in enumerate(DIRECTORY)}
    regs=dict(zip(REGISTERS,image[280:296]))
    require(all(qword(image,24)<=x<BASE+len(image) and x%4==0 for x in pcs.values())
            and len(set(pcs.values()))==len(pcs),'invalid labels')
    require(all(0<x<32 for x in regs.values()) and sorted(image[277:280])==[8,16,24],'invalid layout')
    return dict(head=image[277],tail=image[278],trace=image[279],registers=regs,pc=pcs,
                initial=qword(image,224),maximum=qword(image,232),entry=qword(image,24),
                main=qword(image,192),tags={k:qword(image,240+8*i) for i,k in enumerate(('Nil','Pair','Atom','Delay'))})


def build_tools(folder):
    folder.mkdir(exist_ok=True,parents=True)
    binaries={}
    for name,opts in [('guest',[]),('observer',['-DOBSERVER']),('buffer',['-DBUFFERED']),
                      ('buffer-observer',['-DBUFFERED','-DOBSERVER']),
                      ('device',['-DINJECT_IO']),('device-observer',['-DINJECT_IO','-DOBSERVER'])]:
        binaries[name]=folder/name
        subprocess.run(['gcc',*FLAGS,'-Wall','-Wextra','-Werror',*opts,
                        ROOT/'tools/Guest.c','-o',binaries[name]],check=True)
    return binaries


def load_csv(path):
    with path.open() as f:
        return [{k:v if k=='event' else int(v) for k,v in row.items()} for row in csv.DictReader(f)]


def compress(path):
    target=path.with_suffix(path.suffix+'.gz')
    with path.open('rb') as source, gzip.GzipFile(filename=str(target),mode='wb',mtime=0) as dest:
        while data:=source.read(1<<20):
            dest.write(data)
    path.unlink()
    return target


def hits(report,name):
    return report['events'][name]['visits']


def neutral_env():
    return {k:v for k,v in os.environ.items() if not k.startswith('VERTO_')}


def observe(elf,inp,folder,*,vm=GUEST,instruments=None,expected=None,status=0,
            audit=False,trace=False,from_reuse=False,pcs=False,service=False,buffer=False,scripts=None,normal=None):
    """Run both ways. 'normal' is allowed only for an already logged clean build."""
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    image=elf.read_bytes()
    if isinstance(inp,Path):
        inp=inp.read_bytes()
    registers=directory(image)
    if instruments is None:instruments=ROOT/'build'
    viewer=instruments/('buffer-observer' if buffer else 'observer')
    if buffer:vm=instruments/'buffer'
    if scripts and not buffer:
        vm=instruments/'device'
        viewer=instruments/'device-observer'
    env=neutral_env()
    if scripts:
        env.update({'VERTO_'+k.upper():','.join(map(str,v)) for k,v in scripts.items()})
    if buffer:env['VERTO_CURSORS']=str(folder/'control-cursors.json')
    t0=monotonic()
    if normal is None:
        output,stats=run(elf,inp,vm=vm,expect=expected,status=status,env=env)
    else:
        output,stats=normal
        require(stats['status']==status and (expected is None or output==expected),'ordinary run')
    t1=monotonic()
    env['VERTO_REPORT']=str(folder/'allocation.json')
    if buffer:env['VERTO_CURSORS']=str(folder/'cursors.json')
    for key,name,flag in [('TRACE','instructions.bin',trace),('PCS','pc.bin',pcs),
                          ('AUDIT','events.csv',audit),('SERVICES','service.csv',service)]:
        if flag:env['VERTO_'+key]=str(folder/name)
    if from_reuse:env['VERTO_FIRST_REUSE']='1'
    if trace and type(trace)==int:env['VERTO_TRACE_LIMIT']=str(trace)
    observed,duplicate=run(elf,inp,vm=viewer,status=status,env=env)
    measurement=json.loads((folder/'allocation.json').read_bytes())
    require(output==observed and stats==duplicate and all(stats[k]==measurement[k] for k in COMMON),
            'normal and observer disagree',folder,stats,duplicate)
    m=measurement
    require(m['claims']==m['fresh']+m['reused']==m['released']+m['live']
            and m['claims']*32==m['allocated'] and m['fresh']*32==m['heap']
            and m['live']*32<=m['peak']<=m['heap'] and m['survivors']==m['reachable_independent']
            and all(m['events'][name]['pc']==address for name,address in registers['pc'].items()),
            'wrong balance or PC',folder)
    require(hits(m,'SlotReady')==m['claims'] and hits(m,'Release')==m['released']
            and hits(m,'FromFree')==m['reused'] and hits(m,'Scan')==m['collections']
            and hits(m,'RestoreDelay')==m['published'] and hits(m,'NewSuspension')==m['delays'],
            'PC/account count disagreement',folder)
    if status==0:
        require(hits(m,'OpenDelay')==m['published'] and (buffer or scripts or m['input_nodes']==len(inp))
                and (buffer or scripts or (m['read_calls']==len(inp)+1 and m['write_calls']==len(output))),
                'successful stream incomplete',folder)
    if buffer:
        cursors=json.loads((folder/'control-cursors.json').read_bytes())
        require(cursors==json.loads((folder/'cursors.json').read_bytes()) and
                cursors['written']==len(output) and not (m['read_calls'] or m['write_calls']),
                'memory service fell through',folder)
        if status==0:
            require(m['input_nodes']==cursors['read']<=len(inp),'missing committed input')
        m['cursors']=cursors
    m.update(elf_sha256=digest(image),input_sha256=digest(inp),output_sha256=digest(output),
             input_bytes=len(inp),image_bytes=len(image),guest=stats,observed_guest=duplicate,
             normal_seconds=None if normal else round(t1-t0,4),observer_seconds=round(monotonic()-t1,4))
    if pcs:
        raw=(folder/'pc.bin').read_bytes()
        require(len(raw)==2*len(image) and sum(x for x, in struct.iter_unpack('<Q',raw))==stats['steps'],
                'PC trace length or sum',folder)
        m['pc_sha256']=digest(raw)
        compress(folder/'pc.bin')
    if trace:
        raw=folder/'instructions.bin'
        start=m['trace_start']
        require(start>0 and raw.stat().st_size==TRACE.size*min(stats['steps']-start+1,int(env.get('VERTO_TRACE_LIMIT',250000))),
                'truncated detail trace')
        m['trace_sha256']=digest(raw)
        compress(raw)
    record(folder/'run.json',m)
    return output,m


def instructions(folder):
    with gzip.open(folder/'instructions.bin.gz','rb') as f:
        while block:=f.read(TRACE.size*1024):
            for seq,pc,*regs in TRACE.iter_unpack(block):
                yield seq,pc,regs

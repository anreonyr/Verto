#!/usr/bin/env python3
"""Check the immutable Core block and count visits to its actual RV64 PCs.

Symbols.probe instruments a separate Verto linker. It must reproduce the
original release exactly before its address table is accepted. A second
runner counts PC visits without reading any source names or matching outputs.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'baseline/check'))
from Symbols import probe, display
CORE='b9f940eb35a24c8d3fcfd479edda42654886f4e311c75db421f48c7b67a62666'
NAMES=['CompilePacket','Endpoint','Settle','Step','Apply','Connect','Join','Next','ProgramImage']
LEGACY=['SitePart','CellPart','Triple']
PIPELINE=['TreeTerm','ProvideTree','Receiver','UpdateFields','TreeCell','CellTokens',
          'Expand','RunTarget','IncomingCells','TargetMatch','ResultCells','Mapped','RVLocation',
          'ContentSource','Realize','GuardWrites','ScheduleCopies','RetireCopy','Redirect','StateImage','Locate']
FLAGS=['-std=gnu11','-O3','-fno-crossjumping','-fno-gcse','-fno-tree-tail-merge']


def digest(data):
    return sha256(data).hexdigest()


def require(condition, *details):
    if not condition:
        raise ValueError(details)


def fixed_core():
    block=json.loads((ROOT/'baseline/check/Inputs.json').read_bytes())['Rewrite.vt'].encode()
    active=[l for l in block.splitlines() if l.strip() and not l.strip().startswith(b'//')]
    require(len(active)==21 and digest(block)==CORE,len(active),digest(block))
    sources={}
    for path in ['baseline/Verto.vt','work/Bridge.vt','work/Verto.vt','tree/Verto.vt',
                 'bridge/Pages.vt','release/Verto.vt']:
        src=(ROOT/path).read_bytes()
        require(src.count(block)==1,path,'Core count')
        sources[path]=dict(sha256=digest(src),offset=src.index(block),copies=src.count(block))
    return dict(sha256=CORE,bytes=len(block),code_lines=len(active),sources=sources)


def pc_observer(out):
    # Extend the unmodified offline VM in an isolated test directory.
    # DISPATCH still executes exactly the original decoded instruction.
    src=(ROOT/'work/Guest.c').read_text()
    def inject(line,extra):
        nonlocal src
        require(src.count(line)==1,'unknown guest spelling',line)
        src=src.replace(line,extra+line)
    inject('Ins *code=malloc', 'uint64_t *visits=calloc(count,sizeof(*visits)); if(!visits)fail("counters");\n    ')
    inject('s=code+i; goto *op[s->op];', '++visits[i]; ')
    inject('return (int)status;', 'if(fwrite(visits,sizeof(*visits),count,stderr)!=count)fail("PC counts");\n        ')
    path=out/'Count.c'
    path.write_text(src)
    subprocess.run(['gcc',*FLAGS,str(path),'-o',str(out/'count')],check=True)
    return digest(src.encode())


def static_labels(image,extended):
    require(extended.startswith(image),'probe changed image prefix')
    base=int.from_bytes(image[80:88],'little')
    main=int.from_bytes(image[192:200],'little')
    labels={}
    aliases=defaultdict(list)
    i=len(image)
    while i<len(extended):
        pc=int.from_bytes(extended[i:i+8],'little')
        i+=8
        end=extended.index(252,i)
        key=extended[i:end]
        require(key not in labels and not pc%8 and base<=pc<base+len(image),'bad label',pc,key)
        labels[key]=pc
        aliases[pc].append(key)
        i=end+1
    require(labels[b'Main']==main,'unrelated symbol stream')
    return base,labels,aliases


def pretty(key):
    try:
        return display(key)
    except ValueError:
        # Local qualified names may have prefix 251 in the post-v15 linker.
        return '@'+key.hex()


def run(vm,image,data,trace=False):
    p=subprocess.run([vm,image],input=data,capture_output=True,timeout=300)
    require(p.returncode==0,'execution error',p.returncode,p.stderr[:160])
    stats,_,counts=p.stderr.partition(b'\n')
    stats=json.loads(stats)
    require(stats['status']==0 and len(p.stdout)==stats['size'],stats)
    counts=[n for n, in struct.iter_unpack('<Q',counts)]
    if trace:
        require(4*len(counts)==image.stat().st_size and sum(counts)==stats['steps'],'wrong PC totals')
    return p.stdout,stats,counts


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('guest',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--report',type=Path,required=True)
    ap.add_argument('--symbols',type=Path,required=True)
    a=ap.parse_args()
    guest=a.guest.resolve()
    out=a.out.resolve()
    out.mkdir(exist_ok=True,parents=True)
    source=(ROOT/'release/Verto.vt').read_bytes()
    cc=ROOT/'release/Verto.elf'
    image=cc.read_bytes()
    report=fixed_core()
    report.update(compiler_sha256=digest(image),counter_source_sha256=pc_observer(out))
    collector=out/'collector.elf'
    data,stats,_=run(guest,cc,probe(source))
    collector.write_bytes(data)
    extended,mapping,_=run(guest,collector,source)
    base,labels,aliases=static_labels(image,extended)
    report['map']=dict(collector_build=stats,collector_run=mapping,labels=len(labels),
                       addresses=len(aliases),prefix_sha256=digest(extended[:len(image)]),
                       suffix_sha256=digest(extended[len(image):]))
    with a.symbols.open('w') as f:
        print('pc\trule\tlabels',file=f)
        for pc,keys in sorted(aliases.items()):
            print(pc,'|'.join(sorted(set(map(pretty,keys)))),'|'.join(k.hex() for k in keys),sep='\t',file=f)
    print('Core PCs',[(n,labels.get(n.encode())) for n in NAMES],flush=True)
    report['traces']={}
    v2=['targets/Copy.vt','targets/Swap.vt','targets/Positions.vt','examples/Cells.vt']
    for text in [*v2,'tests/legacy-parts.vt','release/Verto.vt']:
        inp=(ROOT/text).read_bytes()
        traced,ctrl,hist=run(out/'count',cc,inp,True)
        if text=='release/Verto.vt':
            require(traced==image,'self-hosting image changed under observation')
        else:
            normal,original,_=run(guest,cc,inp)
            require(normal==traced and original==ctrl,'observer changed the result')
        hits={}
        for n in NAMES+LEGACY+PIPELINE:
            key=n.encode()
            if key not in labels:
                continue
            pc=labels[key]
            hits[n]=dict(pc=pc,visits=hist[(pc-base)//4],aliases=[pretty(k) for k in aliases[pc]])
        report['traces'][text]=dict(input_sha256=digest(inp),output_sha256=digest(traced),
                                    guest=ctrl,dispatch_sum=sum(hist),entries=hits)
        print(text,[(n,m['visits']) for n,m in hits.items() if n in NAMES+LEGACY],flush=True)
    a.report.write_text(json.dumps(report,indent=2)+'\n')
    for event in report['traces'].values():
        for name in ['Step','Apply','Connect','Join','Settle','Next']:
            require(event['entries'][name]['visits']>0,name,'did not run')
    for name in LEGACY:
        require(report['traces']['tests/legacy-parts.vt']['entries'][name]['visits']>0,name,'inactive control')
        for text in v2:
            require(report['traces'][text]['entries'][name]['visits']==0,text,name,'used legacy projection')
    print('PASS original 21 lines, one copy and real instruction visits. Legacy projection limited to v1.')


if __name__=='__main__':
    main()

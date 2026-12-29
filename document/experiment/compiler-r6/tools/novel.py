"""Fresh source names, candidate order, data layout, and state copy encodings."""
from pathlib import Path
import argparse
import random
import sys
from common import ROOT,R5,GUEST,RELEASE,compile_file,digest,record,require,run
sys.path.append(str(R5/'tools'))
from rvstate import BASE,RW,execute
import snapshots


def verify(out,variants,seed,compiler=RELEASE,vm=GUEST):
    out.mkdir(parents=True)
    rng=random.Random(seed)
    cases={}
    def source(key,text,cc=compiler):
        file=out/(key+'.vt')
        file.write_text(text,encoding='ascii')
        require(file.read_bytes() not in (ROOT/'release/Verto.vt').read_bytes(),'already in bootstrap')
        elf=file.with_suffix('.elf')
        cases[key]=dict(compilation=compile_file(cc,file,elf,vm=vm),runs=[])
        return elf
    same=['    [a, a] => [a, 33]','    [a, b] => [b, a]']
    other=['    [x, x] => [x, 33]','    [x, y] => [y, x]']
    for num,patterns in enumerate((same,other,list(reversed(other)))):
        key='order'+str(num)
        name='Route'+str(rng.getrandbits(39))
        elf=source(key,'\nMain input => '+name+' input\n'+name+'\n'+'\n'.join(patterns)+
                   "\n    ~ => ['N']\n")
        for data,want in [(b'AA',b'A!' if num<2 else b'AA'),(b'AB',b'BA'),
                          (b'\xff\0',b'\0\xff'),(b'',b'N'),(b'A',None)]:
            actual,stats=run(elf,data,expect=want or b'',status=int(want is None),vm=vm)
            cases[key]['runs'].append(dict(input=data.hex(),expected=(want or b'').hex(),
                                           status=int(want is None),actual=actual.hex(),guest=stats))
    for num in range(7):
        key='remap'+str(num)
        d,v=rng.sample([1,3,4,5,6,9,15,16,18,19,21,23,25,27],2)
        off=rng.choice([-2048,-1016,-96,-24,0,64,192,1016,2040])
        label='Relocate'+str(rng.getrandbits(37))
        disp=str(off)
        elf=source(key,f"""
Platform ~ => [[[['s', 't'], 'a'], ['s', ['t', 'a']], 'v'], [7, 11, 12, 13, 14], [7]]
Location [['s', 't'], 'a'] => ['M', {disp}, 8]
Location 'w' => ['M', {disp}, 8]
Location ['s', ['t', 'a']] => ['R', {d}]
Location 'v' => ['R', {v}]

Main [target, saved, source] => {label} [target, saved, source]
{label} [cell, keep, incoming] =>
    before <- #cell
    edited <- cell {{ # => #incoming }}
    live <- ['?', 'w']
    [';', [edited], [keep {{ # => before }}, incoming {{ # => live }}]]
""")
        for n in range(12):
            regs=[0]+[rng.getrandbits(64) for _ in range(31)]
            regs[8]=BASE
            memory=rng.randbytes(4096)
            slot=BASE+off-RW
            old=int.from_bytes(memory[slot:slot+8],'little')
            value=regs[v]
            result=execute(elf.read_bytes(),regs,memory,trace=True)
            effects=[(e['access'],e['address'],int(e['value'],16)) for e in result.trace if 'access' in e]
            require(result.status==0 and result.regs[d]==old and result.regs[v]==value and
                    result.regs[7:9]==regs[7:9] and result.regs[28:32]==[old,value,d,v]
                    and result.memory==memory[:slot]+value.to_bytes(8,'little')+memory[slot+8:]
                    and effects==[('read',BASE+off,old),('write',BASE+off,value),('read',BASE+off,value)],
                    'version, layout or probe',key,n,effects)
            cases[key]['runs'].append(dict(input=regs,ram=digest(memory),expected=[old,value,d,v],
                                      after=digest(result.memory),result=result.packet(BASE+off,8)))
    cases.update(snapshots.verify(out, compiler, vm))
    variants_seen={}
    for name in ('default','registers'):
        key='swap-'+name
        cc=compiler if name=='default' else variants/'registers/g3.elf'
        e=source(key,(R5/'targets/Swap.vt').read_text(),cc)
        code=e.read_bytes()
        for x,y in [(1,2),(2**64-1,0),(0x17,0x17),(0x274a6df13f,0x4444444444444444)]:
            regs=list(range(32))
            regs[5:7]=[x,y]
            regs[8]=BASE
            mem=bytes(range(256))*16
            res=execute(code,regs,mem,trace=True)
            require(res.status==0 and res.regs[5:7]==[y,x] and res.regs[28:]==[y,x,5,6]
                    and all(res.regs[k]==regs[k] for k in [2,7,8]) and res.memory==mem,
                    'incorrect copy rotation')
            cases[key]['runs'].append(dict(initial=regs,expected=[y,x,5,6],actual=res.packet()))
        variants_seen[name]=[v['word'] for v in res.trace]
    require(variants_seen['default']!=variants_seen['registers'] and
            any(int(x,16)&127==51 for x in variants_seen['registers']),'no alternative state copy')
    result=dict(passed=True,seed=seed,cases=cases,executions=sum(len(v['runs']) for v in cases.values()))
    record(out/'result.json',result)
    print('PASS fresh source order and mapping, protected registers, probes, alias traffic and state copies',
          result['executions'],'runs',flush=True)
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('variants',type=Path)
    ap.add_argument('--compiler',type=Path,default=RELEASE)
    ap.add_argument('--vm',type=Path,default=GUEST)
    ap.add_argument('--seed',type=int,required=True)
    opts=ap.parse_args()
    verify(opts.out.resolve(),opts.variants.resolve(),opts.seed,opts.compiler.resolve(),opts.vm.resolve())

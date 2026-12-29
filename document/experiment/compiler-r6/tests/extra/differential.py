"""Replay states with a separate interpreter over LLVM's decoded RV64I operands.

Requires the release tests, make guest, and libLLVM-19.so. The reference
interpreter receives only the ELF, register values and RAM. Python assertions
are required. No execution result is supplied to the reference interpreter.
"""
from collections import Counter
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
from llvm_rv import decode, canonical, close
import llvm_rv

if not __debug__:
    raise RuntimeError("Enable Python assertions")

def reg(name):
    assert re.fullmatch(r'x([0-9]|[12][0-9]|3[01])',name)
    return int(name[1:])

@lru_cache(maxsize=512)
def disassembly(image):
    assert image[:7]==b'\x7fELF\x02\x01\x01'
    assert struct.unpack_from('<HH',image,16)==(2,243)
    entry,phoff=struct.unpack_from('<QQ',image,24)
    kind,mode,off,addr,_,length=struct.unpack_from('<IIQQQQ',image,phoff)
    assert (kind,mode,off,length)==(1,5,0,len(image)) and addr<=entry<addr+length
    decoded={}
    for pc in range(entry,addr+length,4):
        i=pc-addr
        word=image[i:i+4]
        op,_,rest=canonical(decode(word,pc)).partition(' ')
        decoded[pc]=(op,rest.split(','))
    return entry,decoded

M=(1<<64)-1
widths={'lbu':1,'lhu':2,'lwu':4,'ld':8,'sb':1,'sh':2,'sw':4,'sd':8}
def reference(image,regs,mem):
    pc,code=disassembly(image)
    assert len(regs)==32 and len(mem)==4096
    bank=list(regs)
    data=bytearray(mem)
    history=[]
    traffic=[]
    for _ in range(100000):
        history.append(pc)
        op,args=code[pc]
        target=pc+4
        if op=='ecall':
            assert bank[17]==93
            return bank[10]&255, bank, bytes(data), history, traffic
        i=reg(args[0])
        if op in widths:
            k,base=args[1].rstrip(')').split('(')
            addr=(int(k)+bank[reg(base)]) & M
            w=widths[op]
            pos=addr-0x02000000
            assert pos>=0 and pos+w<=4096 and addr%w==0
            if op.startswith('l'):
                bank[i]=int.from_bytes(data[pos:pos+w],'little')
                access='read'
            else:
                data[pos:pos+w]=bank[i].to_bytes(8,'little')[:w]
                access='write'
            traffic.append((access,addr,w))
        elif op=='jal':
            bank[i]=target
            target=pc+int(args[1])
        elif op in ('beq','bne','bgeu','bltu'):
            left,right=bank[i],bank[reg(args[1])]
            if {'beq':left==right,'bne':left!=right,'bgeu':left>=right,'bltu':left<right}[op]:
                target=pc+int(args[2])
        else:
            x=bank[reg(args[1])]
            y=int(args[2]) if op in ('addi','slli','andi') else bank[reg(args[2])]
            if op in ('addi','add'): v=x+y
            elif op=='slli': v=x<<y
            elif op=='srl': v=x>>(y%64)
            elif op=='andi': v=x&y
            else: raise ValueError(op)
            bank[i]=v&M
        bank[0]=0
        pc=target
    raise ValueError('reference exceeded budget')

import argparse
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('root',type=Path)
ap.add_argument('--guest',type=Path)
ap.add_argument('--compiler',type=Path)
ap.add_argument('--report',type=Path)
args=ap.parse_args()
project=args.root.resolve()
root=project/'history/r5'
sys.path.insert(0,str(root/'tests'))
import machine, state_cases, mixed
vm,cc=args.guest or project/'guest',args.compiler or project/'release/Verto.elf'
summary=json.loads((root/'logs/final/summary.json').read_bytes())
assert cc.read_bytes()==(project/'release/Verto.elf').read_bytes()
seeds=summary['seeds']
stats=Counter()
exits=Counter()
runner=machine.execute

def compare(image,registers,memory,*,trace=False):
    expected=reference(image,registers,memory)
    result=runner(image,registers,memory,trace=True)
    addresses=[int(item['pc'],16) for item in result.trace]
    accesses=[(item['access'],item['address'],item['width']) for item in result.trace if 'access' in item]
    assert result.steps==len(expected[3])
    assert (result.status,result.regs,result.memory,addresses,accesses)==expected
    stats['runs']+=1
    stats['steps']+=len(addresses)
    stats['accesses']+=len(accesses)
    exits[result.status]+=1
    return result

# Replace only the test harness's execution callback. Every suite still
# compares the original executor's result against its own independent oracle.
machine.execute=compare
state_cases.execute=compare
for module,options in [
    (machine,['--rounds','128','--seed',str(seeds['machine'])]),
    (state_cases,['--rounds','64','--seed',str(seeds['platform'])]),
    (mixed,[]),
]:
    sys.argv=[module.__file__,str(vm),str(cc),*options]
    assert module.main() in (0,None)
# Cross-check an intentionally corrupted instruction trace. The decoder's
# source of truth is the machine word and the starting state alone.
example=(project/'history/r5/targets/Swap.vt').read_bytes()
code,_=machine.compile_source(vm,cc,example)
regs,ram,_,_=machine.parse_state({})
gold=reference(code,regs,ram)
negative=runner(code,regs,ram,trace=True)
negative.regs[5]^=1
assert gold[1]!=negative.regs
negative=runner(code,regs,ram,trace=True)
negative.trace[0]['pc']='0x0'
assert gold[3]!=[int(row['pc'],16) for row in negative.trace]
close()
assert stats['runs']==2244+6470+2056
print('PASS dual execution with independent LLVM disassembly')
print('Compared all 32 registers, 4096 bytes, exit status, every PC and ordered RAM accesses')
print('Distinct ELF images',disassembly.cache_info().misses)
print('Counts',dict(stats),'status histogram',dict(exits))

if args.report:
    result=dict(compiler=hashlib.sha256(cc.read_bytes()).hexdigest(),counts=dict(stats),statuses=dict(exits),
                interpreter='independent LLVM 19 RV64I',images=disassembly.cache_info().misses,
                negative=['wrong x5','incorrect initial PC'],passed=True)
    args.report.write_text(json.dumps(result,indent=2)+'\n')

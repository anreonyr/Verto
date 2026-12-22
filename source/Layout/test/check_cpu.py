"""Executed compiler + independently checked RV64 fragments. No host compilation of rules."""
from functools import lru_cache
from support import RUN, target, execute as run_image
import random,subprocess
from pathlib import Path
from collections import Counter
from unicorn import Uc,UC_ARCH_RISCV,UC_MODE_RISCV64,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE,UC_MEM_WRITE
from unicorn.riscv_const import UC_RISCV_REG_PC as PC,UC_RISCV_REG_A0 as A0,UC_RISCV_REG_RA as RA,UC_RISCV_REG_A1 as A1
from llvm_check import assemble
stats=Counter()
rand=random.Random(44)
def code(src,deny=False):
    p=subprocess.run([RUN,target('mixed')],input=src.encode(),capture_output=True,timeout=15)
    assert p.returncode==int(deny) and bool(p.stdout)!=deny,(src,p.returncode,p.stdout.hex(),p.stderr)
    stats['rejected' if deny else 'compiled']+=1
    return p.stdout
def llvm(got,*ops):
    expected=assemble(('\n'.join(['.text','.option norvc','.option norelax',*ops,'jalr x0, 0(ra)',''])).encode())
    assert expected==got,(ops,got.hex(),expected.hex())
    stats['LLVM']+=1

@lru_cache(None)
def ex(name):
    return run_image(target('mixed'), Path('examples', name + '.vt').read_bytes())
def pick(x,pos,w):
    return x>>pos & ((1<<w)-1)
def execute(blob,fields=(),project=None,adv=0,tag='',show=0,bit=None):
    for k,base in enumerate([0x20000,0x20348,0x20ff0]):
        m=Uc(UC_ARCH_RISCV,UC_MODE_RISCV64)
        m.mem_map(0x10000,4096)
        m.mem_map(0x20000,8192)
        m.mem_write(0x10000,blob)
        raw=bytearray(rand.randbytes(8192))
        start=base-0x20000
        if k==0:raw[start:start+32]=bytes(range(1,33))
        m.mem_write(0x20000,bytes(raw))
        x=out=int.from_bytes(raw[start:start+32],'little')
        expect=base+adv if project is None else project(x)
        allowed=set()
        for pos,width,new in fields:
            v=new(x) if callable(new) else new
            mask=((1<<width)-1)<<pos
            out=(out & ~mask) | ((v<<pos)&mask)
            allowed.update(range(pos//8,(pos+width+7)//8))
        raw[start:start+32]=out.to_bytes(32,'little')
        accesses=[]
        def trace(m,op,address,size,value,data):
            accesses.append((op==UC_MEM_WRITE,address-base,size))
        m.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,trace)
        m.reg_write(A1,19)
        m.reg_write(A0,base)
        m.reg_write(RA,0x10ff0)
        m.emu_start(0x10000,0x10ff0,count=900)
        assert m.reg_read(PC)==0x10ff0 and m.reg_read(A0)==expect,(tag,k,blob.hex(),expect,m.reg_read(A0))
        assert m.mem_read(0x20000,8192)==raw,(tag,fields,blob.hex(),accesses,raw[start:start+20],m.mem_read(base,20))
        for write,d,n in accesses:
            assert d>=0 and d+n<=32 and d%n==0,(tag,d,n)
            if write:assert set(range(d,d+n))<=allowed,(tag,d,n)
        if bit is not None:assert not accesses and m.reg_read(A1)==bit
        if show and k==0:print(tag,'bytes after:',bytes(m.mem_read(base,show)).hex(' '))
        stats['executions']+=1

def run_case(src, inputs, *, result=None, edit=None, last=None, writes=None):
    assert (result is None) != (edit is None)
    blob = code(src)
    assert 0 < len(blob) < 0xff0
    cpu = Uc(UC_ARCH_RISCV, UC_MODE_RISCV64)
    cpu.mem_map(0x10000, 4096)
    cpu.mem_map(0x20000, 4096)
    cpu.mem_write(0x10000, blob)
    base = 0x20008
    events = []
    if last is not None or writes is not None:
        def log(cpu, op, p, n, value, data):
            events.append((op==UC_MEM_WRITE, p-base, n))
        cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, log)
    for x in inputs:
        events.clear()
        raw = b'12345678'+x.to_bytes(32,'little')+b'ABCDEFGH'
        cpu.mem_write(base-8,raw)
        cpu.reg_write(A0,base)
        cpu.reg_write(RA,0x10ff0)
        cpu.emu_start(0x10000,0x10ff0,count=3000)
        want = base if edit else result(x)
        out = edit(x) if edit else x
        assert cpu.reg_read(PC)==0x10ff0 and cpu.reg_read(A0)==want, (src,x,cpu.reg_read(A0),want)
        assert cpu.mem_read(base-8,len(raw))==raw[:8]+out.to_bytes(32,'little')+raw[-8:], (src,x,out)
        if last is not None:
            assert events[-1]==(False,last,1) and not any(w for w,p,n in events), (src,events)
        if writes is not None:
            assert [(p,n) for w,p,n in events if w]==writes(x), (src,x,events)
        stats['executions']+=1
    return blob

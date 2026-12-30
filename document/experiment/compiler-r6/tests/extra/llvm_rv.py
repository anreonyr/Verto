"""Extra offline check using LLVM's RISC-V decoder. Requires Linux libLLVM-19."""
import collections as coll, ctypes as ct, hashlib, json, re, struct, subprocess as sp, sys
from pathlib import Path
llvm=ct.CDLL('libLLVM-19.so')
for suffix in ['TargetInfo','Target','TargetMC','Disassembler','AsmPrinter']:
    f=getattr(llvm,'LLVMInitializeRISCV'+suffix)
    f.argtypes=[]
    f.restype=None
    f()
P,S,I,U=ct.c_void_p,ct.c_char_p,ct.c_int,ct.c_uint64
llvm.LLVMCreateDisasmCPUFeatures.argtypes=[S,S,S,P,I,P,P]
llvm.LLVMCreateDisasmCPUFeatures.restype=P
llvm.LLVMDisasmInstruction.argtypes=[P,S,U,U,P,ct.c_size_t]
llvm.LLVMDisasmInstruction.restype=ct.c_size_t
llvm.LLVMDisasmDispose.argtypes=[P]
llvm.LLVMDisasmDispose.restype=None
triple=b'riscv64-unknown-linux-gnu'
c=llvm.LLVMCreateDisasmCPUFeatures(triple,b'generic-rv64',b'-m,-a,-f,-d,-c,-v',None,0,None,None)
assert c
def decode(insn,pc):
    buf=ct.create_string_buffer(255)
    used=llvm.LLVMDisasmInstruction(c,insn,len(insn),pc,buf,255)
    if used!=4: raise ValueError((pc,insn.hex(),used,buf.value))
    return ' '.join(buf.value.decode().split()).replace(', ',',')
names='zero ra sp gp tp t0 t1 t2 s0 s1 a0 a1 a2 a3 a4 a5 a6 a7 s2 s3 s4 s5 s6 s7 s8 s9 s10 s11 t3 t4 t5 t6'.split()
def canonical(asm):
    tokens=asm.split()
    name=tokens[0]
    args=tokens[1].split(',') if len(tokens)>1 else []
    if name=='mv': name,args='addi',[*args,'0']
    elif name=='li': name,args='addi',[args[0],'zero',args[1]]
    elif name=='nop': name,args='addi',['zero','zero','0']
    elif name=='j': name,args='jal',['zero',args[0]]
    elif name in ['beqz','bnez']: name,args=name[:-1],[args[0],'zero',args[1]]
    def lookup(m):
        val=m.group(0)
        return 'x'+str(names.index(val)) if val in names else val
    args=[re.sub(r'\b[a-z][a-z0-9]*\b',lookup,arg) for arg in args]
    return name+(' '+','.join(args) if args else '')

def close():
    llvm.LLVMDisasmDispose(c)

"""Optional cross-check with the LLVM 19 integrated RISC-V assembler."""
import ctypes as c
import struct
from pathlib import Path
ll=c.CDLL("libLLVM-19.so")
P=c.c_void_p
S=c.c_char_p
I=c.c_int
def fn(n,rs,*args):
    f=getattr(ll,"LLVM"+n)
    f.argtypes=args
    f.restype=rs
    return f

for kind in ("TargetInfo","Target","TargetMC","AsmParser","AsmPrinter"):
    fn("InitializeRISCV"+kind,None)()
triple=b"riscv64-unknown-elf"
t=P()
err=S()
assert not fn("GetTargetFromTriple",I,S,P,P)(triple,c.byref(t),c.byref(err))
tm=fn("CreateTargetMachine",P,P,S,S,S,I,I,I)(t,triple,b"generic-rv64",b"-c",0,0,0)
def assemble(code):
    m=fn("ModuleCreateWithName",P,S)(b"compute")
    fn("SetTarget",None,P,S)(m,triple)
    fn("SetModuleInlineAsm2",None,P,S,c.c_size_t)(m,code,len(code))
    out=P()
    assert not fn("TargetMachineEmitToMemoryBuffer",I,P,P,I,P,P)(tm,m,1,c.byref(err),c.byref(out)),err.value
    data=c.string_at(fn("GetBufferStart",P,P)(out),fn("GetBufferSize",c.c_size_t,P)(out))
    shoff=struct.unpack_from("<Q",data,40)[0]
    num,si=struct.unpack_from("<HH",data,60)
    sh=[struct.unpack_from("<IIQQQQIIQQ",data,shoff+64*i) for i in range(num)]
    base=sh[si][4]
    for s in sh:
        if data[base+s[0]:].startswith(b".text\x00"):
            return data[s[4]:s[4]+s[5]]
    raise ValueError("missing text section")

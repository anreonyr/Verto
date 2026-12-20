"""Independent disassembly and reassembly of every instruction using LLVM."""
import ctypes as c
import ctypes.util
from collections import Counter
from pathlib import Path
from struct import unpack_from
from sys import argv
from llvm_asm import assemble

def disassemble(blob):
    lib=c.CDLL(c.util.find_library("LLVM-19"))
    ptr=c.c_void_p
    for name in ("TargetInfo","Target","TargetMC","Disassembler"):
        getattr(lib,"LLVMInitializeRISCV"+name)()
    create=lib.LLVMCreateDisasmCPUFeatures
    create.argtypes=[c.c_char_p]*3+[ptr,c.c_int,ptr,ptr]
    create.restype=ptr
    ctx=create(b'riscv64-unknown-linux-gnu',b'generic-rv64',b'-c',None,0,None,None)
    assert ctx
    instr=lib.LLVMDisasmInstruction
    instr.argtypes=[ptr,ptr,c.c_uint64,c.c_uint64,ptr,c.c_size_t]
    instr.restype=c.c_size_t
    data=c.create_string_buffer(blob)
    buf=c.create_string_buffer(256)
    lines=[]
    for i in range(0,len(blob),4):
        assert instr(ctx,c.byref(data,i),4,0,buf,256)==4,i
        lines.append(buf.value.decode('ascii'))
    lib.LLVMDisasmDispose.argtypes=[ptr]
    lib.LLVMDisasmDispose(ctx)
    return '\n'.join(lines)+'\n'

def verify(image):
    data=Path(image).read_bytes()
    begin=unpack_from('<Q',data,24)[0]-unpack_from('<Q',data,80)[0]
    end=unpack_from('<Q',data,96)[0]
    assert begin==4096 and begin<end<524288
    code=data[begin:end]
    asm=disassemble(code)
    Path('build/reassembled.s').write_text(asm)
    encoded=assemble(64,asm)
    assert code==encoded,(len(code),len(encoded))
    hits=Counter()
    for i in range(0,len(code),4):
        u=unpack_from('<I',code,i)[0]
        opcode=u&127
        if opcode==23:
            v=unpack_from('<I',code,i+4)[0]
            assert (v&0x707f)==19 and (u>>7&31)==(v>>15&31)==(v>>7&31)
            d=c.c_int32(u&0xfffff000).value+(c.c_int32(v).value>>20)
            hits['AUIPC+ADDI']+=1
        elif opcode==111:
            d=(c.c_int32(u).value>>31<<20)|(u&0xff000)|((u>>20&1)<<11)|((u>>21&1023)<<1)
            hits['JAL']+=1
        elif opcode==99:
            d=(c.c_int32(u).value>>31<<12)|((u>>7&1)<<11)|((u>>25&63)<<5)|((u>>8&15)<<1)
            hits['branch']+=1
        else:
            continue
        assert 0<=i+d<len(code) and (i+d)%4==0,(i,d)
    print("LLVM 19 disassembly + reassembly:",len(code)//4,"identical words")
    print("Checked alignment and range of all static destinations:",dict(hits))
verify(argv[1])

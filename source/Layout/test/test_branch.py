"""Exercise actual generated RV64I code. Only the oracle sees Python integers."""
from check_cpu import code,ex,assemble,Path,stats,llvm
from unicorn import Uc, UC_ARCH_RISCV, UC_MODE_RISCV64, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_WRITE
from unicorn.riscv_const import UC_RISCV_REG_PC as PC,UC_RISCV_REG_A0 as A0,UC_RISCV_REG_RA as RA
def source(n):
    return Path('examples',n+'.vt').read_text()
def ops(blob):
    return [int.from_bytes(blob[i:i+4],'little') for i in range(0,len(blob),4)]
def branches(blob):
    return sum((op&127)==99 for op in ops(blob))
def run(blob,tag,tests,trace=False):
    cpu=Uc(UC_ARCH_RISCV,UC_MODE_RISCV64)
    cpu.mem_map(0x10000,4096)
    cpu.mem_map(0x20000,4096)
    assert len(blob)<0xff0
    cpu.mem_write(0x10000,blob)
    events=[]
    def track(cpu,op,address,n,value,data):
        events.append(('W' if op==UC_MEM_WRITE else 'R',address-base,n))
    if trace: cpu.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,track)
    count=0
    for count,(old,new,ret,expected) in enumerate(tests,1):
        base=0x20008+8*(count%3)
        before=b'\xa5'*8+old.to_bytes(32,'little')+b'\x5a'*8
        cpu.mem_write(base-8,before)
        cpu.reg_write(RA,0x10ff0);cpu.reg_write(A0,base)
        events.clear()
        cpu.emu_start(0x10000,0x10ff0,count=1200)
        assert cpu.reg_read(PC)==0x10ff0
        assert cpu.reg_read(A0)==(base if ret is None else ret),(tag,old,ret,cpu.reg_read(A0))
        got=bytes(cpu.mem_read(base-8,48))
        assert got==before[:8]+new.to_bytes(32,'little')+before[-8:],(tag,old,new,got.hex())
        if expected is not None: assert events==expected,(tag,old,events,expected)
    stats['executions']+=count
    print(tag,len(blob),'bytes',branches(blob),'branches',count,'runs')
def rw(n):
    return [('R',n,1),('W',n,1)]
def put(x,pos,v):return (x&~(1<<pos))|(int(v)<<pos)
for name in ['Flip','Gate']:
    assert ex(name)==assemble(Path('generated',name+'.s').read_bytes())
    stats['LLVM']+=1
llvm(ex('Equal'),'lbu t0,0(a0)','lbu t1,1(a0)','bne t0,t1,.Lne','lbu t0,2(a0)','ori t0,t0,1','sb t0,2(a0)','ret','.Lne:','lbu t0,2(a0)','andi t0,t0,254','sb t0,2(a0)')
run(ex('Flip'),'Flip',((x,x^1,None,rw(0)) for x in range(256)),True)
run(ex('Gate'),'Gate',((x*65536+0x5aa5,x*65536+0x5aa5,0xa5 if x&1 else 0x5a,[('R',2,1),('R',0 if x&1 else 1,1)]) for x in range(256)),True)
run(ex('Any'),'Any',((x,put(x,4,bool(x&15)),None,rw(0)) for x in range(256)),True)
run(ex('NestedAny'),'NestedAny',((x,put(x,8,bool(x&255)),None,[('R',0,1)]+rw(1)) for x in range(512)),True)
assert branches(ex('Any'))==4 and branches(ex('NestedAny'))==8
def equal_tests():
    for x in range(65536):
        orig=x | ((x%2+0x9a)<<16)
        yield orig,put(orig,16,x%256==x//256),None,None
run(ex('Equal'),'Equal',equal_tests())
def nested_tests():
    for x in range(256):
        orig=(x<<24)|0xba0871
        a,b,c,d=[(x>>k)&1 for k in range(4)]
        if a and b: new=put(put(orig,26,d),27,c)
        elif a: new=put(orig,26,1)
        else: new=orig
        yield orig,new,None,None
run(ex('Runtime'),'Runtime',nested_tests())
assert branches(ex('Runtime'))==2
# Known input, shadowed clause and identical output fold to the same leaf.
flip=source('Flip')
direct=code(flip.split('Flip flag')[0]+'*}')
for program in [flip.replace('Flip flag','Flip .'),flip.replace("* => .","* => *"),flip.replace("* => .","_ => *")]:
    assert code(program)==direct
# Input aliases fold at compile time, while two sites with the same
# layout remain a content test.
same=source('Equal')
known=code(same.replace('Same a b','Same a a'))
assert not branches(known)
run(known,'same site',[(0,65536,None,None)])
# Re-test the same site on the taken path, also in the opposite polarity.
again=flip.replace("* => .","* => .").replace('Flip flag','Outer flag flag')+"""
Outer
    * x => Flip x
    . x => Flip x
"""
assert code(again)==ex('Flip')
bit='Bit :: .\nBit :: *\n'
# Widths need not be byte-aligned.
small=bit+'Pair :: (Bit, Bit)\nStep s :: (f :: Bit, a :: Pair, b :: Pair) => s{f => Equal a b}\nEqual #x #x => *\nEqual _ _ => .\n'
run(code(small),'packed equality',((x,put(x,0,((x>>1)&3)==((x>>3)&3)),None,None) for x in range(256)))
# Guard selection must see input state, even if the same record changes.
both=bit+"""Step s :: (a :: Bit, b :: Bit) => s{
    a => Flip a
    b => Flip a
}
Flip
    * => .
    . => *
"""
run(code(both),'two writes',((x,(x&~3)|(0 if x&1 else 3),None,None) for x in range(256)))
# Unmatched paths and invalid leaf encodings fail before any output.
for bad in [flip.split("    . => *")[0],flip.replace(". => *",". => 2"),flip.replace("* => .","* => Missing x"),flip.replace("* => .","* => i32 1"),flip.replace("* => .","#alone => .")]:
    code(bad,True)
def float_matches(bits):
    # The target's 32 bits may differ from the compiled Form by any one
    # bit, including the sign. Include the two signed zero encodings.
    words=[bits,0,0x80000000,0xffffffff,0x7fc00000]+[bits^(1<<i) for i in range(32)]
    for word in words:
        for high in [0xaa,0x55]:
            old=(high<<32)|word
            yield old,put(old,32,word==bits),None,[('R',0,4)]+rw(4)
run(ex('MatchForm'),'compare constant f32',float_matches(0x408e3886),True)
assert branches(ex('MatchForm'))==1
for text,bits in [('-0',0x80000000),('-4.4444',0xc08e3886),('0',0)]:
    run(code(source('MatchForm').replace('4.4444',text)),'exact '+text,float_matches(bits),True)
run(ex('SelectForm'),'choose f32',(((i<<32)|0xbadf00d0,(i<<32)|(0x408e3886 if i&1 else 0x80000000),None,[('R',4,1),('W',0,4)]) for i in range(256)),True)
assert branches(ex('SelectForm'))==1
# An encoded byte produced by the ordinary head pattern. Swap the operands
# so a known Form is now the first occurrence of #x.
ascii_src=source('MatchForm').replace('word :: Word','word :: Byte').replace('word f32("4.4444")','First("4") word')+'\nFirst ((x) _) => x\n'
run(code(ascii_src),'quoted head',((x,put(x,8,x==52),None,None) for x in range(256)))
print('PASS runtime',dict(stats))

"""RV64I execution against a reference scanner. A guard page follows the
last permitted byte. The compiler never receives test data or the length."""
from check_cpu import Path,assemble,code,ex,stats
from unicorn import Uc,UC_ARCH_RISCV,UC_MODE_RISCV64,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE,UC_MEM_WRITE
from unicorn.riscv_const import UC_RISCV_REG_PC as PC,UC_RISCV_REG_A0 as A0,UC_RISCV_REG_A1 as A1,UC_RISCV_REG_RA as RA,UC_RISCV_REG_SP as SP
import random,itertools
def source(name):
    return Path('examples',name+'.vt').read_text()
for n in ['ReadAny','DynamicAny']:
    assert ex(n)==assemble(Path('generated',n+'.s').read_bytes()),n
    stats['LLVM']+=1
    print(n,len(ex(n)),'bytes LLVM exact',ex(n).hex(' '))
class Runner:
    def __init__(self,blob,write=False):
        self.cpu=m=Uc(UC_ARCH_RISCV,UC_MODE_RISCV64)
        m.mem_map(0x10000,4096);m.mem_map(0x20000,16384)
        m.mem_write(0x10000,blob)
        self.write=write
        self.events=[]
        def track(m,op,addr,n,val,data):
            self.events.append(('W' if op==UC_MEM_WRITE else 'R',addr-self.base,n))
        m.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,track)
    def run(self,n,x,actions=(None,1,0)):
        # Outcome for head 0, head 1, empty. None denotes recursion.
        m=self.cpu; write=self.write
        nbytes=(n+int(write)+7)//8
        x&=(1<<(nbytes*8))-1
        index=0
        while index<n:
            value=actions[(x>>index)&1];index+=1
            if value is not None:break
        else:value=actions[2]
        loads=(index+7)//8
        # Empty read-only input deliberately points to unmapped memory.
        self.base=base=0x24000-nbytes
        self.events.clear()
        raw=b'\x96'*8+x.to_bytes(nbytes,'little')
        m.mem_write(base-8,raw)
        m.reg_write(A0,base);m.reg_write(A1,n);m.reg_write(RA,0x10ff0);m.reg_write(SP,0x700000)
        m.emu_start(0x10000,0x10ff0,count=30+12*(index+1))
        assert m.reg_read(PC)==0x10ff0 and m.reg_read(SP)==0x700000
        assert m.reg_read(A0)==(base if write else value),(n,x&65535,value,m.reg_read(A0))
        after=(x&~(1<<n))|(value<<n) if write else x
        assert bytes(m.mem_read(base-8,nbytes+8))==b'\x96'*8+after.to_bytes(nbytes,'little'),(n,x&65535)
        expected=[('R',i,1) for i in range(loads)]
        if write:expected.extend([('R',n//8,1),('W',n//8,1)])
        assert self.events==expected,(n,self.events[:10],expected[:10])
        stats['executions']+=1
        return value,loads

read=Runner(ex('ReadAny'));update=Runner(ex('DynamicAny'),True)
for n in range(13):
    for x in range(1<<n):
        read.run(n,x|(-1<<n))
        update.run(n,x|(-1<<(n+1))|((not x)<<n))
print('all inputs up to 12 bits, poisoned padding, opposite initial output',stats['executions'])
rng=random.Random(20261222)
for n in [0,1,2,7,8,9,15,16,17,31,32,33,63,64,65,127,128,129,255,256,257,1023,1024,1025,4095,4096,4097,8193,65537]:
    for x in [0,1,1<<max(0,n-1),(-1<<n),rng.getrandbits(n+8),1<<(n//2)]:
        read.run(n,x)
        update.run(n,x)
print('read n=65537, first/last/none',read.run(65537,1),read.run(65537,1<<65536),read.run(65537,0))
print('output after partial byte',update.run(9,0))
assert code(source('ReadAny').replace('Flags','Stream').replace('Bit','Switch').replace('Any','Find').replace('xs','rest'))==ex('ReadAny')
assert code(source('ReadAny').replace("((.) xs)","((_) xs)"))==ex('ReadAny')
assert code(source('ReadAny').replace("    ((*) _) => *","    ((*) _) => *\n    ((*) _) => ."))==ex('ReadAny')
assert code(source('ReadAny').replace('Read flags :: Flags','Read (flags :: Flags)'))==ex('ReadAny')
# Declaring an output bit alone never writes it. At a byte boundary the
# unused output lives on the guard page, including the empty input.
pure=source('DynamicAny').replace('s{out => Any flags}', 'Any flags')
for src in [pure,pure.replace('Step s :: (','Step (')]:
    blob=code(src)
    assert blob==ex('ReadAny')
    fn=Runner(blob)
    for n in (0,1,7,8,9,16,64):
        for x in (0,1,1<<max(n-1,0),-1):
            fn.run(n,x)
print('PASS pure dynamic calls with a declared output bit')
allfn=Runner(ex('ReadAll'))
for n in range(9):
    for x in range(1<<n):
        allfn.run(n,x,(0,None,1))
# Generate all transition tables possible with this head alphabet.
prefix=source('ReadAny').split('\nAny\n')[0]+'\nAny\n'
rhs={None:'Any rest',0:'.',1:'*'}
for z,o,e in itertools.product([None,0,1],[None,0,1],[0,1]):
    src=prefix+f"    ((.) rest) => {rhs[z]}\n    ((*) rest) => {rhs[o]}\n    () => {rhs[e]}\n"
    fn=Runner(code(src))
    for n in range(6):
        for x in range(1<<n):
            fn.run(n,x,(z,o,e))
print('18 transition tables and shadowing OK')
for bad in [
    prefix+"    ((x) xs) => Any x\n    () => .",
    prefix+"    ((x) xs) => Any Any(xs)\n    () => .",
    prefix+"    ((x) xs) => Any xs",
    prefix+"    ((*) xs) => *\n    () => .",
    prefix+"    (x, y) => *\n    _ => .",
    prefix+"    ((#x) #x) => *\n    _ => .",
    source('ReadAny').replace('((Bit) Flags)','((Bit) Bad)'),
    source('ReadAny').replace('((Bit) Flags)','((Bit) Flags)\nFlags :: (Bit, Bit)'),
    source('ReadAny').replace('Flags :: ()\n',''),
    source('ReadAny').replace('Bit :: .\nBit :: *','Bit :: (., .)\nBit :: (*, *)'),
    source('DynamicAny').replace('out => Any flags','flags => Any flags')
]:
    code(bad,True)
print('PASS dynamic',dict(stats))

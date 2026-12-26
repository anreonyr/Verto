"""Run generated instructions and check every bit of literal comparisons."""
from check_cpu import code, execute, stats, Path, ex
from unicorn import Uc, UC_ARCH_RISCV, UC_MODE_RISCV64
from unicorn.riscv_const import UC_RISCV_REG_PC as PC, UC_RISCV_REG_RA as RA, UC_RISCV_REG_A0 as A0
from fractions import Fraction
def source(name):
    return Path('examples',name+'.vt').read_text()
base=source('LiteralForms').split('Set s')[0]
def store(shape,expr):
    return base+'F s :: (x :: '+shape+') => s{x => '+expr+'}\n'
def raw(s):
    bs=s.translate(str.maketrans('01','.*'))
    return bs if len(bs)==1 else '('+bs+')'
def bits(n,w):
    return raw(format(n,'0%db'%w)[::-1])
def check(blob,width,want):
    execute(blob,[(0,width,want)])
def run(blob,tests):
    cpu=Uc(UC_ARCH_RISCV, UC_MODE_RISCV64)
    cpu.mem_map(0x10000,4096)
    cpu.mem_map(0x20000,4096)
    cpu.mem_write(0x10000,blob)
    for old,new in tests:
        cpu.mem_write(0x20000,old.to_bytes(16,'little'))
        cpu.reg_write(A0,0x20000)
        cpu.reg_write(RA,0x10ff0)
        cpu.emu_start(0x10000,0x10ff0,count=900)
        assert cpu.reg_read(PC)==0x10ff0 and cpu.reg_read(A0)==0x20000
        assert int.from_bytes(cpu.mem_read(0x20000,16),'little')==new
        stats['executions']+=1

text=int.from_bytes(b'3.33333','little')
# 2 <= 3.33333 < 4. Round the significand with exact rational arithmetic.
word=(127<<23)+round(Fraction(333333,100000)*2**22)
assert word==0x40555547
assert bits(word,32)=='(***...*.*.*.*.*.*.*.*.*.......*.)'
combo=ex('LiteralForms')
execute(combo,[(0,56,text),(56,32,word),(88,10,0x2a8)],tag='7 ASCII bytes, binary32, 10 raw bits',show=13)
assert code(source('LiteralForms').replace('f32 "3.33333"',bits(word,32)))==combo
assert code(store('Seven','"3.33333"'))==code(store('Seven',bits(text,56)))
a=code(store('Word','f32 "3.33333"'))
assert a==code(store('Word',bits(word,32)))
check(a,32,word)
print('PASS constant folding, word bytes',a.hex(' '))
val=text | (0x2a8<<56)
pairs=[]
for x in [val]+[val^(1<<k) for k in range(66)]:
    for h in range(2):
        pad=0xa5<<100
        pairs.append((pad | x | (h<<66), pad | x | ((x==val)<<66)))
run(ex('LiteralMatch'),pairs)
run(ex('LiteralFlip'),((v,v^1) for v in range(256)))
for k in range(16):
    run(code(store('Nibble',bits(k,4))),((v,(v&240)|k) for v in range(256)))
for k in range(2):
    check(code(store('Bit',bits(k,1))),1,k)
    execute(code(base+'F (x :: Bit) => '+bits(k,1)),project=lambda x:k)
for t in ['[]','[0 1]','[015]','[1111','1111]','[[1]]','[0\n1]','[000]','[00000]','[0//1]','[01_]']:
    code(store('Nibble',t),True)
for shape,arg in [('Word','"3.33333"'),('Seven','f32 "3.33333"'),('Byte','*'),('Ten','(*.*.*.*)'),('Word','f32 x')]:
    code(store(shape,arg),True)
check(code(store('Word','"[01]"')),32,int.from_bytes(b'[01]','little'))
check(code(store('Nibble','(*, (.*), .)')),4,5)
check(code(store('Bit','First (*...)')+'First ((h) _) => h\n'),1,1)
anybits=source('ReadAny').replace('((*) _)','((*)_)').replace('((.) xs)','((.)xs)')
assert code(anybits)==ex('ReadAny')
print('PASS literals, matches, recursion, malformed input and width checks',dict(stats))

"""Execute writes, comparisons and copies on the actual compiled code."""
from check_cpu import code, execute, stats, pick, Path, ex
from unicorn import Uc,UC_ARCH_RISCV,UC_MODE_RISCV64
from unicorn.riscv_const import UC_RISCV_REG_PC as PC,UC_RISCV_REG_RA as RA,UC_RISCV_REG_A0 as A0
base=Path('examples/Float.vt').read_text().split('Set s')[0]+'Flat :: (Bit, Bit, Bit, Bit)\nOdd :: (Bit, Pair, Bit)\n'
def check(blob, cases):
    cpu=Uc(UC_ARCH_RISCV,UC_MODE_RISCV64)
    cpu.mem_map(0x10000,4096)
    cpu.mem_map(0x20000,4096)
    cpu.mem_write(0x10000,blob)
    for old,want in cases:
        cpu.mem_write(0x20000,old.to_bytes(8,'little'))
        cpu.reg_write(A0,0x20000)
        cpu.reg_write(RA,0x10ff0)
        cpu.emu_start(0x10000,0x10ff0,count=500)
        assert cpu.reg_read(PC)==0x10ff0 and cpu.reg_read(A0)==0x20000
        assert int.from_bytes(cpu.mem_read(0x20000,8),'little')==want,(old,want,blob.hex())
        stats['executions']+=1
same='\nSame\n    (#x,#x) => *\n    (_,_) => .\n'
def bits(n):return '('+' '.join('*' if n&(1<<i) else '.' for i in range(4))+')'
for n in range(16):
    writes=[];matches=[]
    for shape in ('Flat','Nibble','Odd'):
        w=code(base+f'Set s :: (x :: {shape}) => s{{x => {bits(n)}}}')
        writes.append(w)
        check(w,((old,(old&~15)|n) for old in range(256)))
        m=code(base+f'Test s :: (x :: {shape}, hit :: Bit) => s{{hit => Same (x,{bits(n)})}}'+same)
        matches.append(m)
        check(m,((old,(old&~16)|(((old&15)==n)<<4)) for old in range(256)))
    assert len(set(writes))==len(set(matches))==1
print('PASS flat, paired and asymmetric keys; 16 values x 256 initial bytes; identical code in each group')
for a,b in [('Flat','Nibble'),('Nibble','Flat'),('Odd','Flat')]:
    copy=code(base+f'F s :: (x :: {a}, y :: {b}) => s{{x => y}}')
    check(copy,((i,(i&240)|(i>>4)) for i in range(256)))
    cmp=code(base+f'F s :: (x :: {a}, y :: {b}, h :: Bit) => s{{h => Same (x,y)}}'+same)
    check(cmp,((i,(i&255)|(((i&15)==((i>>4)&15))<<8)) for i in range(512)))
    swap=code(base+f'F s :: (x :: {a}, y :: {b}) => s{{x => y, y => x}}')
    check(swap,((i,((i&15)<<4)|(i>>4)) for i in range(256)))
print('PASS same-width cross-layout copy, compare, swap')
extra='FlatWord :: ('+', '.join(['Bit']*32)+')\n'
for shape in ('FlatWord','Word'):
    f=code(base+extra+f'F s :: (x :: {shape}) => s{{x => f32 "4.4444"}}')
    assert f==ex('Float')
    execute(f,[(0,32,0x408e3886)])
    m=code(base+extra+f'F s :: (x :: {shape}, h :: Bit) => s{{h => Same (x,f32 "4.4444")}}'+same)
    check(m,((v,v|((v==0x408e3886)<<32)) for v in [0,0x408e3886,0x408e3887]))
for val in ('(* . .)','(* . . . *)'):
    code(base+'F s :: (x :: Nibble) => s{x => '+val+'}',True)
code(base+'F s :: (x :: Nibble, y :: Byte) => s{x => y}',True)
# Keys in the user's order, with the first character at the lowest Site.
swap=code(Path('examples/Fields.vt').read_text())
value=lambda s:int(s.replace(' ','')[::-1],2)
check(swap,[(value('100101 11100 10100 000111'),value('100101 10100 11100 000111'))])
execute(swap,[(6,5,lambda x:pick(x,11,5)),(11,5,lambda x:pick(x,6,5))])
print('PASS 6/5/5/6, f32 on two layouts, width mismatch',dict(stats))

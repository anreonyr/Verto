"""A reference model using only bit positions and the old input."""
from check_cpu import code,execute,stats,Path,pick
from unicorn import Uc,UC_ARCH_RISCV,UC_MODE_RISCV64
from unicorn.riscv_const import UC_RISCV_REG_PC as PC, UC_RISCV_REG_RA as RA, UC_RISCV_REG_A0 as A0
prefix=Path('examples/Float.vt').read_text().split('Set s')[0]+'''Flat :: (Bit, Bit, Bit, Bit)
Odd :: (Bit, Pair, Bit)
Double :: (Word, Word)
Block :: (Double, Double)
Other :: (Word, Double, Word)
'''
def audit(blob,inputs,expect):
    m=Uc(UC_ARCH_RISCV,UC_MODE_RISCV64)
    m.mem_map(0x10000,4096)
    m.mem_map(0x20000,4096)
    m.mem_write(0x10000,blob)
    for i in inputs:
        x=i | (0xa5 << 280)
        m.mem_write(0x20000,x.to_bytes(40,'little'))
        m.reg_write(A0,0x20000)
        m.reg_write(RA,0x10ff0)
        m.emu_start(0x10000,0x10ff0,count=1800)
        assert m.reg_read(PC)==0x10ff0 and m.reg_read(A0)==0x20000
        out=int.from_bytes(m.mem_read(0x20000,40),'little')
        assert out==expect(x),(hex(x),hex(out),hex(expect(x)))
        stats['executions']+=1
same='\nSame\n    (#x,#x) => *\n    (_,_) => .\n'
def bit(x,n,v):return (x&~(1<<n))|(int(v)<<n)
# Split both the source and the destination in three unrelated ways.
for form in ['(*, y, .)','((*, y), .)','(*, (y, .))']:
    writes=[];tests=[]
    for layout in ['Odd','Nibble','Flat']:
        src=prefix+'F s :: (x :: '+layout+', y :: Pair, h :: Bit) => s{'
        write=code(src+'x => '+form+'}')
        writes.append(write)
        audit(write,range(256),lambda v:(v&~15)|1|((v>>3)&6))
        for args in ['(x,'+form+')','('+form+',x)']:
            test=code(src+'h => Same '+args+'}'+same)
            tests.append(test)
            audit(test,range(256),lambda v:bit(v,6,(v&15)==(1|((v>>3)&6))))
    assert len(set(writes))==len(set(tests))==1
print('PASS open expressions, both comparison orders, independent groupings')
# All inputs must be sampled before either destination is written.
f=code(prefix+'''F r :: (x :: Nibble, y :: Pair) => r{
    x => (*, y, .)
    y => Tail x
}
Tail (_, a) => a
''')
audit(f,range(256),lambda v:(v&~63)|1|((v>>3)&6)|((v&12)<<2))
# Two independent edits cannot trade width, even when the parent width matches.
code(prefix+'''F s :: (x :: Odd) => s{x => Bad x}
Bad r :: (a, b, c) => r{
    a => b
    b => a
}
''',True)
for expr in ['(*, y)','(*, y, ., *)']:
    code(prefix+'F s :: (x :: Nibble, y :: Pair) => s{x => '+expr+'}',True)
    f=code(prefix+'F s :: (x :: Nibble, y :: Pair, h :: Bit) => s{h => Same (x,'+expr+')}'+same)
    audit(f,range(256),lambda v:bit(v,6,False))
print('PASS old-state reads, compensating width errors, size mismatch in writes and matches')
# The two 128-bit layouts disagree at both internal cuts.
swap=code(prefix+'F s :: (x :: Block, y :: Other) => s{x => y, y => x}')
m=(1<<128)-1
vectors=[0,m,m<<128,(1<<256)-1,0x12345678abcdef<<90]+[1<<k for k in range(256)]
audit(swap,vectors,lambda v:(v&~((1<<256)-1))|((v&m)<<128)|((v>>128)&m))
cmp=code(prefix+'F s :: (x :: Block, y :: Other, h :: Bit) => s{h => Same (x,y)}'+same)
audit(cmp,vectors+[v|(1<<256) for v in vectors],lambda v:bit(v,256,(v&m)==((v>>128)&m)))
literal='('+' '.join('*' if i in (0,63,64,127) else '.' for i in range(128))+')'
expected=sum(1<<i for i in (0,63,64,127))
store=code(prefix+'F s :: (x :: Other) => s{x => '+literal+'}')
audit(store,vectors,lambda v:(v&~m)|expected)
test=code(prefix+'F s :: (x :: Other, h :: Bit) => s{h => Same (x,'+literal+')}'+same)
audit(test,[expected]+[expected^(1<<n) for n in range(128)],lambda v:bit(v,128,(v&m)==expected))
print('PASS 128-bit literal, cross-layout copy / swap and equality')
# A scalar result is the zero-extended Form, including a signed literal's
# declared low bits. Applying #v cannot change how the return is extended.
for w in (8,16,32,64):
    for n in (-1,-2**(w-1),2**(w-1)-1):
        head=prefix+'F (x :: Byte) => '
        direct=code(head+f'i{w} {n}')
        projected=code(head+f'Form i{w} {n}\nForm #v => v')
        assert direct==projected,(w,n)
        execute(direct,project=lambda _:n%(1<<w),tag=(w,n))
assert code('F x[8] => i8 -1')==code('F x[8] => Form i8 -1\nForm #v => v')==code('F x[8] => (********)')
for expr in ['i8 -129','i8 128','i16 1','(* .)','Missing a']:
    code(prefix+f'F s :: (a :: Byte) => s{{a => {expr}}}',True)
print('PASS scalar returns and rejections',dict(stats))

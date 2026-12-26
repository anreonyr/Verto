"""Both paths run natively inside the RV64I interpreter. LLVM only checks output."""
from pathlib import Path
from subprocess import run
from support import RUN, target
from llvm_check import assemble
from unicorn import Uc, UC_ARCH_RISCV, UC_MODE_RISCV64
from unicorn.riscv_const import UC_RISCV_REG_X0, UC_RISCV_REG_PC
def compile_one(s, reject=False):
    p=run([RUN,target('addi')],input=s.encode(),capture_output=True,timeout=10)
    assert p.returncode==int(reject) and (not reject or not p.stdout),(s,p.returncode,p.stdout.hex(),p.stderr)
    return p.stdout
def effect(d,s,n):
    names=f'x{d}' if d==s else f'x{d},x{s}'
    k=str(n) if n>=0 else f'Neg({-n})'
    return f'Plus r :: ({names}) => r{{x{d} => Add (x{s},{k})}}'
def direct(d,s,n):
    return f'Addi x{d} x{s} {n}'
items=[(5,6,n) for n in range(-2048,2048)]+[(d,s,[0,1,-1,2047,-2048][(d+s)%5]) for d in range(1,32) for s in range(32)]
ref=assemble(('.text\n.option norvc\n.option norelax\n'+''.join(f'addi x{d},x{s},{n}\n' for d,s,n in items)).encode())
assert len(ref)==4*len(items)
for i,fields in enumerate(items):
    expected=ref[4*i:4*i+4]
    assert compile_one(direct(*fields))==expected,fields
    assert compile_one(effect(*fields))==expected,fields
print('PASS',len(items),'cases per path against LLVM, 4096 immediates and 992 register pairs')
bad=['Addi x5 x32 1','Addi x05 x6 8','Addi x5 x6 -','Addi x5 x6 18446744073709551615','Addi x5 x6 -18446744073709551615',effect(0,6,1),'F r :: (x5,x6) => r{x5 => Add (x5,x6)}','F r :: (x5,x6) => r{x5 => x6\nx6 => x5}', 'F (x5,x5) => (x5,x5)']
bad += ['F r = (x5,x6) => r{x5 => x6}', 'F r :: (x5 x6) => r{x5 => x6}',
        'F r :: (x5,x6) => r{x5 => Add x6 (Neg 4)}']
for n in [-2049,2048]:
    bad.extend([direct(5,6,n),effect(5,6,n)])
for case in bad:compile_one(case,True)
assert compile_one('F (x5) => (x5)')==b''
assert compile_one(direct(0,6,1))==bytes.fromhex('13 00 13 00')
for name in ('Plus.vt','Nested.vt','Direct.txt'):
    assert compile_one(Path('examples',name).read_text())==bytes.fromhex('93 02 83 00')
for name,fields in [('Copy.vt',(5,6,0)), ('Load.vt',(5,0,8)), ('Stack.vt',(2,2,-16))]:
    d,s,n=fields
    expected=assemble(f'.text\n.option norvc\naddi x{d},x{s},{n}\n'.encode())
    assert compile_one(Path('examples',name).read_text())==expected,name
print('PASS rejected',len(bad),'unchanged state, x0 distinction and all six example files')
for d,s,n in [(5,6,8),(2,2,-16),(5,0,8),(5,5,-2048),(5,6,2047)]:
    blob=compile_one(effect(d,s,n))
    cpu=Uc(UC_ARCH_RISCV,UC_MODE_RISCV64)
    cpu.mem_map(0x10000,4096)
    cpu.mem_write(0x10000,blob)
    for val in (0,1,2**63,2**64-1):
        old=[0]+[i*103 for i in range(1,32)]
        if s:old[s]=val
        for i,x in enumerate(old):cpu.reg_write(UC_RISCV_REG_X0+i,x)
        cpu.emu_start(0x10000,0x10004,count=1)
        old[d]=(old[s]+n)%2**64
        assert cpu.reg_read(UC_RISCV_REG_PC)==0x10004
        assert [cpu.reg_read(UC_RISCV_REG_X0+i) for i in range(32)]==old
print('PASS 20 stepped instructions, all 32 registers and PC')

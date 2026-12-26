"""Check common Form, labelled structure and explicit cuts in all six orders."""
from support import RUN, target
import sys, subprocess
from itertools import permutations
from unicorn import Uc,UC_ARCH_RISCV,UC_MODE_RISCV64
from unicorn.riscv_const import UC_RISCV_REG_RA as RA,UC_RISCV_REG_PC as PC,UC_RISCV_REG_A0 as A0

elf = sys.argv[1] if len(sys.argv)>1 else target('mixed')
terms={'A':'(*...)','B':'((*.), (..))','X':'x'}
tests=[
 ('tie','(#v,#v,#v)','*','','111111'),
 ('shape','(#v,#v,#v)','Shape v','Shape\n    (a, b) => *\n    (a, b, c, d) => .','000000'),
 ('middle','(#v,middle :: #v,#v)','Shape middle','Shape\n    (a, b) => *\n    (a, b, c, d) => .',None),
 ('split','(#v,#v,#v)','Split v','Split\n    [lo[2], hi[2]] => *\n    _ => .','111111'),
]
orders=list(map(''.join,permutations('ABX')))
print('order',*orders)
errors=0
for label,pat,rhs,helper,want in tests:
    values=[]
    for order in orders:
        args=','.join(terms[x] for x in order)
        src=f'F s[8] :: [x[4]] => Use ({args})\nUse\n    {pat} => {rhs}\n    (_,_,_) => .\n{helper}\n'
        blob=subprocess.run([RUN,elf],input=src.encode(),capture_output=True,check=True,timeout=15).stdout
        cpu=Uc(UC_ARCH_RISCV,UC_MODE_RISCV64)
        cpu.mem_map(0x10000,4096)
        cpu.mem_map(0x20000,4096)
        cpu.mem_write(0x10000,blob)
        cpu.mem_write(0x20000,b'\xf1')
        cpu.reg_write(A0,0x20000)
        cpu.reg_write(RA,0x10ff0)
        cpu.emu_start(0x10000,0x10ff0,count=500)
        assert cpu.reg_read(PC)==0x10ff0 and cpu.mem_read(0x20000,1)==b'\xf1'
        values.append(cpu.reg_read(A0))
    expected=[int(c) for c in want] if label!='middle' else [int(o[1]=='B') for o in orders]
    print(label, *values, 'expected',*expected)
    errors+=sum(v!=e for v,e in zip(values,expected))
print('24 executions, wrong', errors)
raise SystemExit(int(errors>0))

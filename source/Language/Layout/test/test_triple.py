"""Run with make test SCOPE=source/Language/Layout/test/test_triple.py.
Check all six orders of three Forms against an independent byte-level oracle.
Exit 1 if the equality contract is violated.
"""
from itertools import permutations
from pathlib import Path
from support import RUN, target
import subprocess
from unicorn import Uc, UC_ARCH_RISCV, UC_MODE_RISCV64
from unicorn.riscv_const import UC_RISCV_REG_PC,UC_RISCV_REG_A0,UC_RISCV_REG_RA

defs=Path('examples/Flat4.vt').read_text().split('Set s')[0]
layouts={
    'Flat':defs+'Test s :: (x :: Flat, hit :: Bit)',
    'Nibble':defs+'Test s :: (x :: Nibble, hit :: Bit)',
    'x[4]':'Test s[8] :: [x[4], hit[1]@4]',
    'x[4] nested':'Test s[8] :: [x[4] :: [lo[2], hi[2]], hit[1]@4]',
}
terms={'A':'(*...)','B':'((*.), (..))','X':'x','C':'((.*), (..))'}
cpu=Uc(UC_ARCH_RISCV, UC_MODE_RISCV64)
base=0x20010
cpu.mem_map(0x10000,4096)
cpu.mem_map(0x20000,4096)
runs=compiled=failures=0
def test(head,order,expected):
    global runs,compiled,failures
    args=','.join(terms[i] for i in order)
    pattern=','.join(['#v']*len(order))
    fallback=','.join(['_']*len(order))
    src=head+f' => s{{hit => Same ({args})}}\nSame\n    ({pattern}) => *\n    ({fallback}) => .\n'
    blob=subprocess.run([RUN,target('mixed')],input=src.encode(),capture_output=True,check=True,timeout=15).stdout
    assert 0 < len(blob)<4096,src
    compiled+=1
    pc=0x10000
    cpu.mem_write(pc,blob)
    cpu.ctl_remove_cache(pc,pc+4096)
    yes=bad=0
    for old in range(256):
        before=b'\xa5'*16+bytes([old])+b'\x5a'*16
        cpu.mem_write(base-16,before)
        cpu.reg_write(UC_RISCV_REG_A0,base)
        cpu.reg_write(UC_RISCV_REG_RA,0x10ff0)
        cpu.emu_start(pc,0x10ff0,count=512)
        after=bytes(cpu.mem_read(base-16,len(before)))
        assert cpu.reg_read(UC_RISCV_REG_PC)==0x10ff0 and cpu.reg_read(UC_RISCV_REG_A0)==base
        assert before[:16]==after[:16] and before[17:]==after[17:] and not (old^after[16])&0xef,src
        got=(after[16]>>4)&1
        yes+=got
        bad+=got!=expected(old&15)
        runs+=1
    failures+=bad
    print(f'{order}: yes={yes} wrong={bad} bytes={len(blob)}')
triple_wrong=pair_wrong=0
for name,head in layouts.items():
    print(name)
    start=failures
    for order in ['XAB','XBA','AXB','ABX','BXA','BAX']:
        test(head,order,lambda x:x==1)
    triple_wrong+=failures-start
    for order in ['AX','XA','BX','XB','AAX','AXA','XAA']:
        test(head,order,lambda x:x==1)
    start=failures
    for order in ['AB','BA']:
        test(head,order,lambda x:True)
    pair_wrong+=failures-start
    for order in permutations('ACX'):
        test(head,''.join(order),lambda x:False)
print(f'compiled={compiled}, executions={runs}, wrong={failures}')
print(f'Triple permutations: {triple_wrong}/6144 wrong')
print(f'Pure A/B comparisons: {pair_wrong}/2048 wrong')
print(f'Other controls: {failures-triple_wrong-pair_wrong}/13312 wrong')
raise SystemExit(int(failures!=0))

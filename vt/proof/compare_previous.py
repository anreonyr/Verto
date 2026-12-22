"""Compare the 75 layout programs with the previous release supplied as argv[1]."""
from hashlib import sha256
from pathlib import Path
import sys
from unicorn import Uc, UC_ARCH_RISCV, UC_MODE_RISCV64, UC_HOOK_MEM_WRITE
from unicorn.riscv_const import UC_RISCV_REG_RA, UC_RISCV_REG_A0, UC_RISCV_REG_PC

assert __debug__
here = Path(__file__).resolve().parents[1]
then = Path(sys.argv[1]).resolve()
assert sha256((then / 'seed/core.elf').read_bytes()).hexdigest() == (
    '26c3f4336a7619d5da8149197b4d1ba40407f3e653f4cedb17f096c60b653487')

def binaries(root):
    return {p.name:p.read_bytes() for p in (root/'layout/generated').glob('*.bin')}

old, new = binaries(then), binaries(here)
assert old.keys() == new.keys() and len(old) == 75
changed = [k for k in sorted(old) if old[k] != new[k]]
assert changed == ['SplitCommon.bin'], changed
print('PASS 74 identical fragments out of 75, changed:', *changed)

def verify(code):
    vm = Uc(UC_ARCH_RISCV, UC_MODE_RISCV64)
    vm.mem_map(0x10000,4096)
    vm.mem_map(0x20000,4096)
    vm.mem_write(0x10000,code)
    writes = []
    vm.hook_add(UC_HOOK_MEM_WRITE,lambda cpu,op,p,n,v,_: writes.append((p,n)))
    for x in range(256):
        vm.mem_write(0x20000,bytes([x]))
        vm.reg_write(UC_RISCV_REG_RA,0x10ff0)
        vm.reg_write(UC_RISCV_REG_A0,0x20000)
        vm.emu_start(0x10000,0x10ff0,count=40)
        assert vm.reg_read(UC_RISCV_REG_PC)==0x10ff0
        assert vm.reg_read(UC_RISCV_REG_A0)==(4 if x&15==1 else 0)
        assert not writes and vm.mem_read(0x20000,1)==bytes([x])
    print(len(code),'bytes',sha256(code).hexdigest(),code.hex())

verify(old[changed[0]])
verify(new[changed[0]])
print('PASS all 256 inputs for each revision, 512 returns checked, no store')

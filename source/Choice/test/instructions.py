"""Independent RV64I instruction semantics, encodings and execution for Choice."""
from itertools import product
from random import Random
from struct import iter_unpack
from subprocess import run

from support import RUN, target
from llvm_check import assemble
from unicorn import Uc, UC_ARCH_RISCV, UC_MODE_RISCV64
from unicorn.riscv_const import UC_RISCV_REG_X0 as X0, UC_RISCV_REG_PC as PC

MASK = (1 << 64) - 1
BASE = 0x10000

# Apply one decoded instruction to two linear (or affine) rows.
def apply(rows, op):
    name,d,s,t = op
    a = rows[s-5]
    b = (0,0,t) if name=='addi' else rows[t-5]
    r = tuple(x-y if name=='sub' else x+y for x,y in zip(a,b))
    return (r,rows[1]) if d==5 else (rows[0],r)

I = ((1,0),(0,1))
OPS = list(product(('add','sub'),(5,6),(5,6),(5,6)))
REV = [p for p in OPS if any(apply(apply(I,p),q)==apply(apply(I,q),p)==I for q in OPS)]
MODES = {I}
for _ in range(2):
    MODES |= {apply(m,p) for m in MODES for p in REV}
OLD = {((1,0),(i,1)) for i in range(-2,3)}
assert OLD <= MODES
TRANSIENT = MODES | {apply(m,p) for m in MODES for p in REV}

def llvm(ops):
    lines = ['.text','.option norvc','.option norelax']
    for name,d,s,t in ops:
        arg = str(t) if name=='addi' else 'x'+str(t)
        lines.append(f'{name} x{d},x{s},{arg}')
    return assemble(('\n'.join(lines)+'\n').encode()) if ops else b''

def decode(blob):
    ops = []
    for w, in iter_unpack('<I',blob):
        d,s,t = (w>>7)&31,(w>>15)&31,(w>>20)&31
        assert d in (5,6) and s in (5,6) and ((w>>12)&7)==0
        if w&127==19:
            assert d==s
            op = ('addi',d,s,(w>>20)-((w>>31)<<12))
        else:
            assert w&127==51 and w>>25 in (0,32)
            op = ('sub' if w>>25 else 'add',d,s,t)
            assert op in REV
        ops.append(op)
    assert llvm(ops)==blob
    return ops

def execute(steps,blob):
    rng = Random(337)
    inputs = [(0,0),(1,MASK),(MASK,1),(MASK,MASK),(1<<63,(1<<63)-1),
              (rng.getrandbits(64),rng.getrandbits(64))]
    u = Uc(UC_ARCH_RISCV,UC_MODE_RISCV64)
    u.mem_map(BASE,4096)
    if blob:
        u.mem_write(BASE,blob)
    for a,b in inputs:
        r = [0]+[rng.getrandbits(64) for _ in range(31)]
        r[5:7] = a,b
        for i,x in enumerate(r):
            u.reg_write(X0+i,x)
        u.reg_write(PC,BASE)
        if blob:
            u.emu_start(BASE,BASE+len(blob),count=len(blob)//4)
        for step in steps:
            if step is None:
                r[5],r[6] = r[6],r[5]
                continue
            k,l = step
            r[5],r[6] = (r[5]+k)&MASK,(r[6]+l)&MASK
        assert u.reg_read(PC)==BASE+len(blob)
        assert [u.reg_read(X0+i) for i in range(32)] == r, (steps,a,b)
    return len(inputs)

def compile_input(exe,text,reject=False):
    p = run([RUN, target(exe.removesuffix('.elf'))],input=text.encode(),capture_output=True,timeout=180)
    assert p.returncode == int(reject) and (not reject or not p.stdout), (text,exe,p.stderr)
    return p.stdout

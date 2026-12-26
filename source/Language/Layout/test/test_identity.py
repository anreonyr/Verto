"""Differential checks on compiled RV64I. Run with make test SCOPE=source/Language/Layout/test/test_identity.py."""
from itertools import permutations
from check_cpu import code, stats, execute, ex, llvm, Path
from unicorn import Uc, UC_ARCH_RISCV, UC_MODE_RISCV64
from unicorn.riscv_const import UC_RISCV_REG_PC as PC, UC_RISCV_REG_A0 as A0, UC_RISCV_REG_RA as RA

rule = '\nSame\n    (#v,#v,#v) => *\n    (_,_,_) => .\n'
tiny = 'F s[8] :: [x[1]@0] => '
padded = ('F s[16] :: [x[8]@0 :: [a[2]@0, b[2]@6], '
          'y[4]@8 :: [m[1], n[3]], z[4]@12] => ')

def bits(x, width):
    return '('+''.join('*' if x >> k & 1 else '.' for k in range(width))+')'

def evaluate(src, inputs, expected):
    """Read-only programs return the result in a0. Check input and guards too."""
    blob = code(src)
    assert 0 < len(blob) < 4080
    cpu = Uc(UC_ARCH_RISCV, UC_MODE_RISCV64)
    cpu.mem_map(0x10000, 4096)
    cpu.mem_map(0x20000, 4096)
    cpu.mem_write(0x10000, blob)
    yes = 0
    for old in inputs:
        raw = b'12345678' + old.to_bytes(32,'little') + b'abcdefgh'
        cpu.mem_write(0x20000, raw)
        cpu.reg_write(A0, 0x20008)
        cpu.reg_write(RA, 0x10ff0)
        cpu.emu_start(0x10000, 0x10ff0, count=1000)
        got = cpu.reg_read(A0)
        assert cpu.reg_read(PC) == 0x10ff0 and got == expected(old), (src,old,expected(old),got)
        assert cpu.mem_read(0x20000, len(raw)) == raw
        stats['executions'] += 1
        yes += got
    return yes

def every(head, terms, inputs, expected):
    counts = [evaluate(head+'Same ('+','.join(order)+')'+rule, inputs, expected)
              for order in permutations(terms)]
    assert len(counts)==6 and len(set(counts))==1, counts
    return counts[0]

# For the original positive example only, all 24 variants have the same
# single comparison. Other orderings need not generate identical code.
sample = ex('SameThree')
llvm(sample, 'lbu t0,0(a0)', 'andi t0,t0,15', 'addi t1,zero,1',
     'bne t0,t1,.Lmiss', 'lbu t0,0(a0)', 'ori t0,t0,16', 'sb t0,0(a0)', 'ret',
     '.Lmiss:', 'lbu t0,0(a0)', 'andi t0,t0,239', 'sb t0,0(a0)')
prefix = Path('examples/Flat4.vt').read_text().split('Set s')[0]
for head in [prefix+'Test s :: (x :: Flat, hit :: Bit)',
             prefix+'Test s :: (x :: Nibble, hit :: Bit)',
             'Test s[8] :: [x[4], hit[1]@4]',
             'Test s[8] :: [x[4] :: [lo[2], hi[2]], hit[1]@4]']:
    for args in permutations(('(*...)','((*.), (..))','x')):
        assert code(head+' => s{hit => Same ('+','.join(args)+')}'+rule)==sample
print('PASS 24 variants match LLVM byte for byte,',len(sample),'bytes')

# Low two bits, four padding bits, high two bits. Compare with independent
# 1+3 and contiguous four-bit fields. Every assignment and padding pattern.
def first(i):
    return (i&3) | ((i>>4)&12)
assert every(padded, ('x','y','z'), range(65536),
             lambda i: first(i)==(i>>8 & 15)==i>>12) == 16*16
print('PASS three live arguments, six orders x 65536 images, 256 matches each')
# Neither inject the gap into x nor let a live neighbour take its place.
assert every(padded, ('x','(*...)','((*.), (..))'), range(256),
             lambda i: first(i)==1)==16
# A single argument can interleave constants, input ranges and subgroups.
assert every(padded, ('(*, a, .)','((*, a), .)','y'), range(4096),
             lambda i: (1 | (i&3)<<1)==i>>8)==256
print('PASS non-contiguous input, constant and live segments')

for terms, same in [
        (('()', '(())', '((), ())'), True),
        (('*', '(*)', '((*), ())'), True),
        (('()', '(.)', '(())'), False),
        (('(*...)', '((*), (..))', '((*.), (..))'), False),
        (('"A"', 'i8 65', bits(65,8)), True),
        (('i8 -1', 'i16 -1', bits(255,8)), False),
        (('1', '01', '001'), False),
        (('0', '.', '(.)'), False),
        (('0', '()', '(())'), False)]:
    assert every(tiny, terms, [0], lambda _: int(same)) == int(same)
assert every(tiny, ('x','(*)','*'), [0,1], lambda i:i)==1
assert every(tiny, ('x','1','*'), [0,1], lambda _:0)==0
assert every(tiny, ('x','(*.)','*'), [0,1], lambda _:0)==0
print('PASS empty, singleton, exact width, opaque atoms, ASCII and signed fields')

for w, literal, v in [(8,'"A"',65), (32,'f32 "4.4444"',0x408e3886)]:
    assert every(f'F s[{w}] :: [x[{w}]] => ',('x',literal,bits(v,w)),
                 [v]+[v^(1<<k) for k in range(w)],lambda i:i==v)==1
v = (1<<127) | (1<<64) | (1<<63) | 1
wide = '('+bits(v,65)+', '+bits(v>>65,63)+')'
assert every('F s[128] :: [x[128]] => ',('x',bits(v,128),wide),
             [v]+[v^(1<<k) for k in range(128)],lambda i:i==v)==1
print('PASS ASCII, binary32 and 128 bits across the 64-bit boundary')

# Identical payload with four different base guarantees. The address is
# aligned, but the compiler may only rely on the stated guarantee.
v = 0x1234E5B6C71F2839
for align in (8,16,32,64):
    head = f'F s[64 {align}] :: [x[64]] => '
    terms = ('x', bits(v,64), '('+bits(v,9)+', '+bits(v>>9,55)+')')
    assert every(head, terms, [v]+[v^(1<<k) for k in range(64)], lambda i:i==v)==1
print('PASS six orders at 8/16/32/64-bit base alignment')

# Structural matching still sees groups, arity and literal boundaries.
for arg, pattern, expected in [
        ('((*.), (..))','(a, b, c, d)',0), ('((*.), (..))','(a, b)',1),
        ('(*...)','((a, b), (c, d))',0), ('((*.), (..))','(*...)',0),
        ('(())','()',0), ('((.))','(.)',0), ('(.)','.',0),
        ('(x, (x))','(*, *)',0), ('((x), x)','(*, *)',0),
        ('(x, (x))','(#v, #v)',1), ('((x), x)','(#v, #v)',1)]:
    src = tiny+f'Pick {arg}\nPick\n    {pattern} => *\n    _ => .\n'
    evaluate(src, [0,1], lambda _:expected)
for args, pattern in [('(*.)','* .'), ('* .','(*.)'), ('(*...)','(#v, #v)'),
                      ('((*.), (..))', '(a, b, c, d)'), ('x x','(#v, #v)')]:
    code(tiny+f'Pick {args}\nPick {pattern} => *\n', True)
# An unlabelled tie always presents flat content, regardless of either tree.
for args, n in [('((*...), ((*.), (..)))',0), ('(((*.), (..)), (*...))',0)]:
    src = tiny+'Use '+args+'\nUse (#v,#v) => Shape v\nShape\n    (a, b) => *\n    (a, b, c, d) => .\n'
    evaluate(src,[0],lambda _:n)
execute(sample, [(4,1,lambda i:int((i & 15)==1))])
print('PASS arity, nested patterns, flat common content, aggregate', dict(stats))

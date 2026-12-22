"""Independent exact-rational oracle, LLVM assembler and RV64 CPU emulator.
The compiler takes the original quoted source as input. No host conversion
is used to construct the code under test."""
from fractions import Fraction
from pathlib import Path
import random
from check_cpu import code, execute, ex, assemble, stats

base=Path("examples/Float.vt").read_text().split("Set s")[0]
def src(expr,shape='Word'):
    return base+'Set s :: (x :: '+shape+') => s{x => '+expr+'}\n'
def float_src(text,shape='Word'):
    return src('f32 "'+text+'"',shape)
def oracle(text):
    n=abs(Fraction(text))
    sign=int(text.startswith('-'))<<31
    if n==0:return sign
    e=n.numerator.bit_length()-n.denominator.bit_length()
    if n<Fraction(2)**e:e-=1
    e=max(-126,e)
    q=round(n*Fraction(2)**(23-e))
    return sign | min(0x7f800000, ((e+126)<<23)+q)
def decimal(n,bits):
    digits=str(n*5**bits).zfill(bits+1)
    return digits[:-bits]+'.'+digits[-bits:]
def check(text):
    inp=float_src(text)
    blob=code(inp)
    execute(blob,[(0,32,oracle(text))],tag=text)

assert assemble(Path('generated/Float.s').read_bytes())==ex('Float')
assert oracle('4.4444')==0x408e3886
assert ex('Float')==code(float_src('4.444400'))==code(src('1083062406'))
print('LLVM exact',ex('Float').hex(' '),flush=True)
execute(ex('Float'),[(0,32,0x408e3886)],tag='aligned',show=8)
execute(ex('PackedFloat'),[(1,32,0x408e3886)],tag='offset 1',show=8)
assert ex('Skip')==ex('Float')
execute(ex('Sign'),[(0,1,1)],tag='sign')
execute(code(Path('examples/Sign.vt').read_text().replace('-4.4444','4.4444')),[(0,1,0)],tag='positive')
execute(ex('Head'),[(0,8,0x34)],tag='head',show=3)
execute(code(base+'F (a :: Word) => f32 "4.4444"'),project=lambda _:0x408e3886)
execute(code(base+'F s :: (x :: Byte) => s{x => Head "4.4444"}\nHead "4.4444" => 7'),[(0,8,7)])
execute(code(base+'F s :: (x :: Byte) => s{x => Empty ""}\nEmpty () => 31'),[(0,8,31)])
execute(code(base+'Set s :: (x :: Byte) => s{x => Head "4.4444"}\nHead ((b) rest) => b'),[(0,8,52)])
execute(code(base+'F s :: (x :: Word) => s{x => f32 "4.4444"}\nf32 y => 123'),[(0,32,123)])
for text in ['4.44','//. ', '(.#)', '=>{}', ' // ', '+-: ', '44AA']:
    execute(code(src('ASCII "'+text+'"')+'// trailing comment\n'),[(0,32,int.from_bytes(text.encode(),'little'))],tag=text)
execute(code(src('i32 "44"')),[(0,32,44)])
for text in ['', 'a', 'x.1','1.a','a1','4.4.4', '4.', '.4','1e1','1//2','-',' 4','4 ','+--5','4\n4','4\r4','4"4','2é']:
    code(float_src(text),True)
for bad in [float_src('1','Half'),float_src('3','Byte'),src('f32 4.4444'),src('f32 "4.44'),src('f32 "4" "4"'),src('f32 44')]:
    code(bad,True)
print('quotes, width, input rejection OK',flush=True)
for text in ['0','-0.000','+000.1','1','2','4.4444','0.4444','-11.5','-1','0.5','0.25','1.9999999999',
             '16777215','16777216','16777217','16777219','33554431',str(2**128-2**104),str(2**128-2**103),str(2**128),
             decimal(2**24+1,24),decimal(2**24+3,24),decimal(2**24+1,24)+'00000000000001',
             decimal(2**25-1,24),decimal(1,149),decimal(1,150),decimal(3,150),decimal(2**24-1,150),
             decimal(2**23-1,149),decimal(1,126),'-'+decimal(1,151)]:
    check(text)
print('ties, signed zero, subnormals, normal boundary, overflow OK',flush=True)
rng=random.Random(4444)
for _ in range(64):
    d=str(rng.randrange(10**rng.randrange(1,24))).zfill(2)
    p=rng.randrange(1,len(d))
    check(rng.choice(['','-','+'])+d[:p]+'.'+d[p:])
for v in [0,1,2047,2048,4095,4096,0x7ffff7ff,0x7ffff800,0x7fffffff,0x80000000,0xfffff800,0xffffffff]:
    execute(code(src(str(v))),[(0,32,v)],tag=v)
print('PASS form',dict(stats))

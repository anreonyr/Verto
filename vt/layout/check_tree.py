"""Generate source patterns. All offsets and masks in this file are oracles only."""
from check_cpu import code,execute,ex,llvm,assemble,pick,Path,stats,rand
prefix=Path('examples/Read.vt').read_text().split('Read (')[0]
def read(blob, pos, width, name):
    execute(blob,project=lambda x:pick(x,pos,width),tag=name)
def write(blob, pos, width, value, name):
    execute(blob,[(pos,width,value)],tag=name)
def source(name):
    return Path('examples',name+'.vt').read_text()

assert ex('DeepSet')==assemble(Path('generated/DeepSet.s').read_bytes())
stats['LLVM']+=1
print('DeepSet LLVM',ex('DeepSet').hex(' '))
execute(ex('DeepSet'),[(25,1,1)],show=6,tag='set 25')
write(code(source('DeepSet').replace('bit => *','bit => .')),25,1,0,'clear')
llvm(ex('DeepRead'),'lbu t0,3(a0)','andi t0,t0,15','or a0,t0,zero')
read(ex('DeepRead'),24,4,'nibble')
llvm(ex('DeepTail'),'lbu a0,1(a0)')
read(ex('DeepTail'),8,8,'cons')
execute(ex('DeepSwap'),[(0,4,lambda x:pick(x,28,4)),(28,4,lambda x:pick(x,0,4))],tag='swap')
# Traversal of every node in a perfect 64-bit tree. No constant bit offsets
# occur in the Verto implementation. Data and expected positions are independent.
names=['Bit','Pair','Nibble','Byte','Half','Word','Double']
for level,t in enumerate(names):
    size=1<<level
    for start in range(0,64,size):
        path='part :: '+t
        for d in range(level,6):
            path='(_, '+path+')' if start&(1<<d) else '('+path+', _)'
        val=rand.getrandbits(size)
        if size==1:val=(start//2)%2
        v=str(val) if size!=1 else ('*' if val else '.')
        base=prefix+'Use (r :: Double) => Pick r\nPick '+path+' => part'
        patch=prefix+'Use s :: (r :: Double) => s{r => Put r}\nPut whole :: '+path+' => whole{part => '+v+'}'
        if size==64:patch=prefix+'Use s :: (r :: Double) => s{r => '+v+'}'
        take=code(base)
        read(take,start,size,path)
        if size>=8:
            op={8:'lbu',16:'lhu',32:'lwu',64:'ld'}[size]
            llvm(take,f'{op} a0,{start//8}(a0)')
        write(code(patch),start,size,val,path)
    print('read/write',64//size,t,'nodes')
# A helper can expose an open tail with a known, contiguous prefix.
# Its address survives the call. Gaps and reordering cannot manufacture one.
view = prefix+'F s :: ((x :: Nibble) (y :: Byte) xs) => '
for rhs, pos in [('s',0), ('Drop s\nDrop ((_) tail) => tail',4),
                 ('((y) xs)',4), ('xs',12)]:
    execute(code(view+rhs), adv=pos//8, bit=pos%8, tag='open tail '+rhs)
for rhs in ['((x) xs)', '((y) (x) xs)', '((*) xs)', '(xs)']:
    code(view+rhs, True)
# A genuine tail has a different extent from its first element.
read(code(prefix+'F w :: Word => Tail w\nTail ((_) xs) => xs'),16,16,'tail of Word')
read(code(prefix+'Row :: (Byte, Byte, Byte, Byte)\nF w :: Row => Tail w\nTail ((_) xs) => xs'),8,24,'three byte tail')
write(code(prefix+'Row :: (Byte, Byte, Byte, Byte)\nF w :: Row => Set w\nSet r :: ((_) rest) => r{rest => 65536}'),8,24,65536,'tail replacement')
# Unequal child widths and non-byte-aligned parent.
extra='Odd :: (Bit, Nibble, Half, Pair)\nWrap :: (Pair, Odd, Byte)\n'
for start,size,name,pat in [(2,1,'Bit','(x, _, _, _)'),(3,4,'Nibble','(_, x, _, _)'),(7,16,'Half','(_, _, x, _)'),(23,2,'Pair','(_, _, _, x)')]:
    pat='(_, '+pat.replace('x','x :: '+name)+', _)'
    read(code(prefix+extra+'F w :: Wrap => Read w\nRead '+pat+' => x'),start,size,'odd')
    write(code(prefix+extra+'F w :: Wrap => Edit w\nEdit r :: '+pat+' => r{x => 1}'),start,size,1,'odd')
# A rebuild returns the packed Form. An explicit edit moves the children in place.
execute(code(prefix+'F w :: Byte => Swap w\nSwap (a, b) => (b, a)'),project=lambda x:pick(x,4,4)|((x&15)<<4),tag='swapped result')
execute(code(prefix+'F w :: Byte => Swap w\nSwap r :: (a, b) => r{a => b, b => a}'),[(0,4,lambda x:pick(x,4,4)),(4,4,lambda x:x&15)],tag='in-byte swap')
write(code(prefix+'F w :: Pair => Both w\nBoth r :: (a, b) => r{\n    a => *\n    b => .\n}'),0,2,1,'both')
write(code(prefix+'F w :: Word => Mark w\nMark r :: (_, (a, b)) => r{b => i8 "44"}'),24,8,44,'integer')
write(code(prefix+'F w :: Double => Mark w\nMark r :: (_, x) => r{x => f32 "4.4444"}'),32,32,0x408e3886,'float')
# Same boundaries after renaming. A redundant decomposition emits nothing.
read(code(prefix+'Other :: (Nibble, Nibble)\nF w :: Half => Get w\nGet (x :: Other, _) => x'),0,8,'alias')
llvm(code(prefix+'F w :: Half => Rebuild w\nRebuild r :: (a, b) => r{a => a, b => b}'))
for bad in [
    'F w :: Word => Get w\nGet (x :: Byte, _) => x',
    'F w :: Word => Get w\nGet (x :: Missing, _) => x',
    'Flat :: (Bit, Bit, Bit, Bit)\nF w :: Byte => Get w\nGet (x :: Flat, _) => x',
    'Alt :: (Bit, Pair)\nAlt :: (Pair, Bit)\nF w :: Alt => Get w\nGet (x, _) => x',
    'F w :: Bit => Get w\nGet ((x) _) => x',
    'F w :: Word => Get w\nGet (_, (x, _, _)) => x',
    'F w :: Word => Edit w\nEdit r :: (x, (a, b)) => r{a => x}',
    'F w :: Word => Edit w\nEdit r :: (x, (a, b)) => r{a => 256}',
    'F w :: Word => Edit w\nEdit r :: (x, y :: (a, b)) => r{\n    y => x\n    a => b\n}',
    'F w :: Word => Edit w\nEdit r :: (x, y) => r{\n    x => y\n    x => y\n}',
    'Bad :: (Bad)\nF w :: Bad => w',
    'Bad :: *\nBad :: (Bad)\nF w :: Bad => w',
]:
    code(prefix+bad,True)
print('PASS tree',dict(stats))

# The parent does not have to fit into a register. The final leaf does.
llvm(ex('WideSet'),'lbu t0,15(a0)','ori t0,t0,2','sb t0,15(a0)')
write(ex('WideSet'),121,1,1,'128-bit parent')
read(code(prefix+'Block :: (Double, Double)\nRead r :: Block => Get r\nGet (_, (_, x)) => x'),96,32,'wide read')
execute(ex('WideSwap'),[(0,128,lambda x:pick(x,128,128)),(128,128,lambda x:pick(x,0,128))],tag='256-bit record',show=32)
code(prefix+'Block :: (Double, Double)\nRead r :: Block => r',True)
code(prefix+'Block :: (Double, Double)\nSet r :: Block => 211',True)
print('PASS tree + wide',dict(stats))

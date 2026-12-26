"""Compile Verto with RV64I Core, then check the emitted code in Unicorn."""
from itertools import permutations
from support import RUN, target
import subprocess
from check_cpu import code, ex, stats, Path, run_case as run, llvm

lib=Path('../source/Library/ProjectFields.vt').read_text()
def source(name):
    return Path('examples',name+'.vt').read_text()
def constant(src, n):
    blob=run(src,[0,0x123456789a,0xffffffffffffffff],result=lambda _:n)
    llvm(blob, f'addi a0,zero,{n}')
    return blob
def table(src):
    got=subprocess.run([RUN,target('map')],input=(src+'\n').encode(),capture_output=True,check=True)
    return got.stdout.decode()
nine='F s[16] :: [a, x[9]@3, b] => '
assert table('s[16] :: [a, x[9]@3, b]')==table('s[16] :: [a[3], x[9], b[4]]')=='s 0 16 8\na 0 3 8\nx 3 9 1\nb 12 4 4\n'
for hole,desc in [('5','- 3 5 0'),('_[5]','_ 3 5 1')]:
    assert table(f's[16] :: [a[3], {hole}, b[8]]')==f's 0 16 8\na 0 3 8\n{desc}\nb 8 8 8\n'
for expr,n in [('Offset x',3),('Size x',9),('Alignment x',1),('SameSite (s,a)',1),('SameSize (s,x)',0)]:
    constant(nine+expr+'\n'+lib,n)
for tag,value in [('ProjectOffset',3),('ProjectSize',9),('SameCell',1),('SameSite',1)]:
    assert constant(source(tag),value)==ex(tag)
constant(nine+'Get x\nGet $n => Width n\nWidth (w, _, _) => i32 w',9)
constant(nine+'Get x\nGet $(n, _, _) => i32 n',9)
constant(nine+'Locate x\nLocate @p => Where p\nWhere (_, n) => i32 n',3)
constant(nine+'Locate x\nLocate @(_, n) => i32 n',3)
pair='F s[8] :: [x[2]] => Pick x\n'
for branch,want in [('#(lo, hi) => (hi, lo)',lambda i:((i&1)<<1)|((i>>1)&1)),
                    ('#(u, u) => *',lambda i:(i&3) in (0,3)),
                    ('#(*.) => *',lambda i:(i&3)==1)]:
    run(pair+'Pick '+branch+'\nPick _ => .',range(256),result=want,writes=lambda _:[])
constant('F s[16] :: [a[3], 5, b[8]] => Pick s\nPick $c => Second c\nSecond (_, _, (_, (q, _))) => i32 q',8)
constant('F s[16] :: [3, x[9], 4] => Offset s\n'+lib,0)
constant('F s[16] :: [3, x[9], 4] => Size s\n'+lib,16)
constant('F s[16] :: [3, x[9], 4] => Size Form s\n'+lib,9)
print('PASS ordinary library, partial and recursive descriptors, parent extent, explicit and implicit padding')

def triple(entry,items,pat):
    return entry+'Test ('+','.join(items)+')\nTest\n    ('+','.join([pat]*3)+') => *\n    (_,_,_) => .\n'
three='F s[24] :: [x[8], y[8], z[8]] => '
nested='F s[16] :: [x[8] :: [a[4], b[4]], y[8]] => '
equal=[v*0x010101 for v in range(256)]
data=equal+[v^(1<<j) for v in equal[::11] for j in range(24)]
for order in permutations('xyz'):
    constant(triple(three,order,'@p'),0)
    constant(triple(three,order,'$(n,_,_)'),1)
    constant(triple(three,order,'$c'),1)
    run(triple(three,order,'#v'),data,result=lambda i:(i&255)==(i>>8&255)==(i>>16))
for order in permutations('sxa'):
    constant(triple(nested,order,'@p'),1)
    constant(triple(nested,order,'$(n,_,_)'),0)
    constant(triple(nested,order,'$c'),0)
print('PASS six permutations of each projection, including same Site with three different extents')

def eq(head,pair,site,cell,size):
    for name,answer in [('SameSite',site),('SameCell',cell),('SameSize',size)]:
        constant(head+name+' '+pair+'\n'+lib,answer)
eq('F s[24] :: [x[8]@0, y[8]@9] => ','(x, y)',0,1,1)
eq('F s[16] :: [x[8 8], y[8 1]] => ','(x, y)',0,0,1)
eq(nested,'(x, y)',0,0,1)
eq(nested,'(x, ((*..*), (**..)))',0,1,1)
eq(nested,'(x, (........))',0,0,1)
eq('F s[16] :: [x[8] :: [a[3], 5], y[8] :: [5, b[3]]] => ','(x, y)',0,0,1)
eq('F s[32] :: [x[16] :: [a[3], 5, b[8]], y[16] :: [m[3], _[5], n[8]]] => ','(x, y)',0,0,1)
eq('F s[16] :: [x[8] :: [8], y[8]] => ','(x, y)',0,0,1)
eq(three,'((x, y), x)',1,0,0)
eq(three,'((x, z), x)',0,0,0)
eq(three,'((y, x), y)',0,0,0)
eq(three,'(Form x, x)',0,1,1)
constant('F s[128] :: [x[64], y[64]] => SameSite ((x, y), x)\n'+lib,1)
constant(nine+'Can 19\nCan $_ => *\nCan _ => .',0)
constant(nine+'Can Form x\nCan @_ => *\nCan _ => .\n'+lib,0)
print('PASS distinct recursive boundaries, offsets, alignments, missing locations and 128-bit intervals')

# Cut the same layout from storage and from a projected Form. The latter
# retains the full declared extent, even when only 11 bits are payload.
repack='F s[16] :: [x[16]] => Use Form x\nUse r :: [a[3], 5, b[8 8]] => '
for expr,expected in [('Size r',16),('Size a',3),('Alignment b',8),
                      ('Size Form r',11),('Size Form b',8)]:
    constant(repack+expr+'\n'+lib,expected)
for arg in ['a','b','r','Site x','Cell x']:
    head=repack if arg in ('a','b','r') else nine
    constant(head+'HasSite '+arg+'\nHasSite @_ => *\nHasSite _ => .\n'+lib,0)
compare=('F s[16] :: [a[3], 5, b[8 8]] => Use (s, Form (a, (.....), b))\n'
         'Use (left, right :: [lo[3], 5, hi[8 8]]) => ')
for expr,n in [('SameSite (left,right)',0),('SameCell (left,right)',1),('SameForm (left,right)',1)]:
    constant(compare+expr+'\n'+lib,n)
head='F s[16] :: [3, x[9], 4] => '
run(head+'Again s\nAgain [a, y[9]@3, b] => y',range(0,65536,17),result=lambda i:(i>>3)&511)
run(repack+'Again r\nAgain [m[8], n[8]] => n\n'+lib,range(0,65536,17),result=lambda i:i>>8)
run(repack+'Form r\n'+lib,range(0,65536,17),result=lambda i:(i&7)|((i>>8)<<3))
# A named recursive product cuts the same boundaries on a virtual source.
prefix=Path('examples/Flat4.vt').read_text().split('Set s')[0]
named=prefix+'F s[8] :: [x[4]] => Use Form x\nUse a[4] :: Nibble => Shape a\n'
run(named+'Shape (low, high) => high\n'+lib,range(256),result=lambda i:(i>>2)&3)
print('PASS recut Form retains complete Cell with logical offsets and no manufactured Site')

two='F s[16] :: [x[8], y[8]] => '
run(two+'Use s\nUse r :: (a :: $c, b :: $c) => r{b => (********)}\nUse r => r{r => r}',
    range(0,65536,31),edit=lambda x:x|0xff00,writes=lambda i:[(1,1)])
run(two+'Use s\nUse r :: (a :: @_, b :: @_) => r{a => (********)}',
    range(0,65536,31),edit=lambda x:x|255,writes=lambda i:[(0,1)])
run(two+'Use s\nUse r :: (a :: @p, b :: @p) => r{a => (********)}\nUse r => r{r => r}',
    range(0,65536,31),edit=lambda x:x,writes=lambda i:[])
run(two+'Use s\nUse r :: (a :: #v, b :: #v) => r{a => (********)}\nUse r => r{r => r}',
    range(65536),edit=lambda i:i|255 if i&255==i>>8 else i,
    writes=lambda i:[(0,1)] if i&255==i>>8 else [])
for arg in ['$p,@p','@p,$p','$p,#p','@p,#p','@n,$(n,_,_)','$(n,_,_),#n','x,x','@x,x']:
    code(two+'Use (x,y)\nUse ('+arg+') => *\n',True)
for arg in ['#v','@p','$(n,_,_)','$c']:
    code(two+'Use x\nUse '+arg+' => *\n',True)
for field in ['x[0]','x[8 3]','x[9 8]@3','x[9]@9','x[8]@7, y[8]@8','x[]','x[8 8 8]','0, x[8]']:
    code(f'F s[16] :: [{field}] => *\n',True)
print('PASS occurrence-specific edits, failed-guard rollback and invalid declarations')
for name,expect in [('ProjectBits',lambda i:(i>>3)&511),
                    ('Projections',lambda i:(i&15)==(i>>8&15))]:
    assert run(source(name),range(65536),result=expect)==ex(name)
assert run(source('ExplicitPadding'),range(65536),edit=lambda i:(i&0xf8)|1|(0x59<<8))==ex('ExplicitPadding')
print('PASS every 16-bit input for reads, combined guards, conditional edits and padding preservation',dict(stats))

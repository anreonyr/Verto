"""Execute actual RV64I and compare the RHS, memory and selected access addresses."""
from itertools import permutations
from check_cpu import code, ex, stats, Path, run_case as run

def use(head,args,rhs,helper='',pat='(#v,#v,#v)',fallback='.'):
    return (head+'Use ('+','.join(args)+')\nUse\n    '+pat+' => '+rhs+
            '\n    (_,_,_) => '+fallback+'\n'+helper+'\n')

tiny='F s[8] :: [x[4]] => '
nested='F s[8] :: [x[4] :: [a[2], b[2]]] => '
padded=('F s[16] :: [x[8]@0 :: [a[2]@0, b[2]@6], '
        'y[4]@8 :: [m[1], n[3]], z[4]@12] => ')
three='F s[24] :: [x[8]@0, y[8]@8, z[8]@16] => '
swap='Swap [lo[2], hi[2]] => (hi, lo)'
shape='Shape\n    (a, b) => .\n    (a, b, c, d) => *'
cuts='Cut\n    [a[3], b[2]] => .\n    [a[2], b[2]] => *'
prefix=Path('examples/Flat4.vt').read_text().split('Set s')[0]
A,B='(*...)','((*.), (..))'
hit=lambda i:(i&15)==1
for head,grouped in [(tiny,False),(nested,True),(prefix+'F s :: (x :: Flat) => ',False),
                     (prefix+'F s :: (x :: Nibble) => ',True)]:
    for args in permutations([A,B,'x']):
        run(use(head,args,'Shape v',shape),range(256),result=hit)
        run(use(head,args,'Cut v',cuts),range(256),result=hit)
        run(use(head,args,'Swap v',swap),range(256),result=lambda i:4*hit(i))
        for pos,name in enumerate(('left','middle','right')):
            flat = args[pos]==A or (args[pos]=='x' and not grouped)
            run(use(head,args,'Shape '+name,shape,'(left :: #v,middle :: #v,right :: #v)'),
                range(256),result=lambda i:flat and hit(i))
print('PASS four layouts, six permutations, common and three labelled shapes, 2+2 cuts')

# Observe which byte is loaded for the returned value, after all guards.
# The load for v is stable even when its first occurrence changes.
same=[i*0x010101 for i in range(256)]
for args in permutations('xyz'):
    run(use(three,args,'v'),same,result=lambda i:i&255,last=0)
    for k,name in enumerate(('l','m','r')):
        src=use(three,args,name,pat='(l :: #v,m :: #v,r :: #v)')
        run(src,same,result=lambda i:i&255,last='xyz'.index(args[k]))
print('PASS common read and all original labelled byte addresses')

# Each field is independently writable. Unequal inputs must reach the
# fallback with no store. An unedited record keeps all its own references.
other=[i^(1<<p) for i in same[::16] for p in range(24)]
def equal3(i):
    return (i&255)==((i>>8)&255)==(i>>16)
def change(head,name,value):
    return (head+'Mark s\nMark\n    r :: (l :: #v, m :: #v, h :: #v) => r{'+
            name+' => '+value+'}\n    r => r{r => r}\n')
for k,name in enumerate('lmh'):
    run(change(three,name,'(*.*..*.*)'),same+other,
        edit=lambda i:((i&~(255<<(8*k)))|(0xa5<<(8*k))) if equal3(i) else i,
        writes=lambda i:[(k,1)] if equal3(i) else [])
    run(change(three,name,'v'),same+other,edit=lambda i:i)
run(three+'s{s => Use s}\nUse\n    r :: (#v, #v, #v) => r\n    r => r\n',
    same+other,edit=lambda i:i,writes=lambda i:[])
code(change(three,'v','(........)'),True)
code(change(three,'m','(....)'),True)
code(tiny+'Use (x,x)\nUse (#v,#v) => v{v => (....)}\n', True)
print('PASS single-site edits, unchanged reconstruction, explicit target and width checks')

def first(i):
    return (i&3)|((i>>4)&12)
def match(i):
    return first(i)==((i>>8)&15)==(i>>12)
def rotate(i):
    return ((i&3)<<2)|((i>>2)&3)
for args in permutations('xyz'):
    run(use(padded,args,'Swap v',swap,fallback='*'),range(65536),
        result=lambda i:rotate(i>>12) if match(i) else 1)
print('PASS 393216 live RHS executions, all input and padding combinations')
for name,mask in [('l',0xc3),('m',0xf00),('h',0xf000)]:
    run(change(padded,name,'(****)'),range(65536),edit=lambda i:i|mask if match(i) else i)
    run(change(padded,name,'v'),range(0,65536,97),edit=lambda i:i)
# Repartition across a physical gap even when every argument has that gap.
for args in permutations(['x','(a, b)','((a), b)']):
    src=use(padded,args,'Part v','Part [l[3], h[1]] => l')
    run(src,range(256),result=lambda i:first(i)&7)
print('PASS edited grouped fields preserve gap bits and untouched siblings')

for args in permutations(['()','(())','((), ())']):
    run(use(tiny,args,'Empty v','Empty () => *'),[0],result=lambda _:1)
for args in permutations(['*','(*)','((*), ())']):
    run(use(tiny,args,'One v','One\n    (*) => .\n    * => *'),[0],result=lambda _:1)
for args in permutations(['x','(x)','((x))']):
    run(use(tiny,args,'First v','First ((h) _) => h'),range(16),result=lambda i:i&1)
    run(use(tiny,args,'Forward v','Forward t => Swap t\n'+swap),
        range(16),result=rotate)
    run(use(tiny,args,'Class v','Class\n    (a, b) => .\n    (a, b, c, d) => *'),
        range(16),result=lambda i:1)
print('PASS empty, one bit, recursive head, forwarding and full flat destructuring')

def bits(n,w):
    return '('+''.join('*' if n>>k&1 else '.' for k in range(w))+')'
for w,v,form in [(8,65,'"A"'), (8,255,'i8 -1'), (32,0x408e3886,'f32 "4.4444"')]:
    for args in permutations(['x',form,bits(v,w)]):
        run(use(f'F s[{w}] :: [x[{w}]] => ',args,'v'),
            [v]+[v^(1<<k) for k in range(w)],result=lambda i:v if i==v else 0)
v=(1<<126)|(1<<64)|7
for args in permutations(['x',bits(v,128),'('+bits(v,65)+', '+bits(v>>65,63)+')']):
    run(use('F s[128] :: [x[128]] => ',args,'Upper v','Upper [l[64], h[64]] => h'),
        [v]+[v^(1<<k) for k in range(128)],result=lambda i:v>>64 if i==v else 0)
# An opaque decimal token is still a token. It can be parsed explicitly
# and cannot be partitioned as a one-bit field.
run(use(tiny,['19']*3,'i8 v'),[0],result=lambda _:19)
run(use(tiny,['19']*3,'Width v','Width\n    a[1] => *\n    _ => .'),[0],result=lambda _:0)
# A fresh occurrence may use v as an ordinary source for a different
# destination. Neither the tie nor the fallback may redirect that edit.
for args in permutations(['x',A,B]):
    src=tiny.replace('x[4]','x[4], y[4]@4')+'s{y => Use ('+','.join(args)+')}\nUse\n    (#v,#v,#v) => v\n    (_,_,_) => (....)\n'
    run(src,range(256),edit=lambda i:(i&15)|(16 if hit(i) else 0))
# Nested applications and independent names must keep their captures local.
mix='Mix (x,y,(x),((y)))'
rule='\nMix (#u,#v,#u,#v) => (v, u)\n'
head='F s[8] :: [x[4], y[4]@4] => '
exchange=lambda i:((i&15)<<4)|(i>>4)
run(head+mix+rule,range(256),result=exchange,writes=lambda _:[])
run(head+'s{s => '+mix+'}'+rule,range(256),edit=exchange)
print('PASS opaque tokens, copy into a distinct field, independent tie groups')
for name in ['SplitCommon','UpdateOccurrence']:
    assert code(Path('examples',name+'.vt').read_text())==ex(name)
print('PASS signed and ASCII values, binary32, 128-bit splits, aggregate',dict(stats))

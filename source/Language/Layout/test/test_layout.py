"""Verify the compiler's actual interval map, including padding and recursion."""
from pathlib import Path
from support import RUN, target
import subprocess
from check_cpu import code, stats

def report(src, reject=False):
    p = subprocess.run([RUN, target('map')], input=(src+'\n').encode(),
                       capture_output=True, timeout=15)
    assert p.returncode == int(reject) and bool(p.stdout) != reject, (src,p)
    if reject:
        return
    stats['layouts'] += 1
    return [(name,int(p),int(n),int(g))
            for name,p,n,g in (row.split() for row in p.stdout.decode().splitlines())]

def layout(src,expected):
    got=report(src)
    assert got==expected,(src,got,expected)

plain=[('s',0,16,8),('a',0,3,8),('x',3,9,1),('b',12,4,4)]
layout('F s[16] :: [a, x[9]@3, b] => x',plain)
layout('F s[16] :: [a[3], x[9], b[4]] => a',plain)
layout('F s[16] :: [a[_], x[9 1]@3, b] => x',plain)
layout('F s[16] :: [\n    a,\n    x [9] @ 3,\n    b\n] => x',plain)
layout('F s[16] :: [a, x[9]@3 :: [c[5], d[4]], b] => d',
       plain[:3]+[('c',3,5,1),('d',8,4,8)]+plain[3:])
layout('F s[16] :: [a[2], x[9]@3, b] => a',
       [plain[0],('a',0,2,8),('-',2,1,0)]+plain[2:])
natural=[('s',0,32,8),('a',0,3,8),('-',3,5,0),('x',8,9,8),
         ('-',17,7,0),('b',24,4,8),('-',28,4,0)]
layout('F s :: [a[3], x[9], b[4]] => x',natural)
layout('Data :: [a[3], x[9], b[4]]\nF s :: Data => b',natural)
layout('Data[16] :: [a, x[9]@3, b]\nF s :: Data => x',plain)
layout('F s :: [a[3], x[9 16], b[4]] => x',
       [('s',0,48,16),('a',0,3,16),('-',3,13,0),('x',16,9,16),
        ('-',25,7,0),('b',32,4,16),('-',36,12,0)])
layout('F s[16] :: [a, b] => s{a => b\nb => a}',
       [('s',0,16,8),('a',0,8,8),('b',8,8,8)])
layout('F s[32] :: [a, b, c] => s{a => (****)\nc => (..******)}',
       [('s',0,32,8),('a',0,4,8),('b',4,20,4),('c',24,8,8)])
layout('F s[32] :: [a, b[8], c] => s{a => b}',
       [('s',0,32,8),('a',0,8,8),('b',8,8,8),('c',16,16,8)])
# Leading holes, zero-based sites and the alignment inherited from a grandparent.
layout('F s[32] :: [x[13]@3 :: [c[5], d[8]], y[16]@16] => d',
       [('s',0,32,8),('-',0,3,0),('x',3,13,1),('c',3,5,1),('d',8,8,8),('y',16,16,8)])

bad=['F s[16] :: [a, b] => a', 'F s[16] :: [a, x[9 8]@3, b] => x',
     'F s[16] :: [a[9], b[8]] => a', 'F s[16] :: [a[8]@2, b[4]@9] => a',
     'F s[16] :: [x[9]@8] => x', 'F s[16] :: [x[3]@9, y[1]@0] => y',
     'F s[16] :: [x[8], y[8 16]] => y', 'F s[15] :: [a, b] => s{a => b\nb => a}',
     'F s[16] :: [a, x[9]@3 :: [c[7], d[3]], b] => c',
     'F s[16] :: [a, x[9]@3 :: [c[5 8]@0, d[4]], b] => d',
     'F s[16] :: [a, x[9]@3, b] => s{x => (****)}',
     'F s[16] :: [a, x[9]@3, b] => s{a => b}',
     'F s[16] :: [a, b, c] => s{a => b}', 'F s[9 8]@3 => s']
bad += ['F s :: [x'+tok+'] => x' for tok in ['[0]','[]','[3 4 5]','[9 0]','[9 3]',
        '[3 4 5]@2','[-1]@3','[foo]','[_]','[2]@1x','[16384]@0','[8]@-1']]
for src in bad:
    report(src,True)
    code(src,True)
print('PASS layout maps, width equations, alignment, ambiguity and invalid input',dict(stats))

layout('s[16] :: [a, x[9]@3, b]',plain)
layout('F s[16] :: [_, x[9]@3, _] => x',
       [('s',0,16,8),('_',0,3,8),('x',3,9,1),('_',12,4,4)])
layout('F s[16] :: [a[3], b[_ 8]] => b',
       [plain[0],plain[1],('-',3,5,0),('b',8,8,8)])
layout('F s[16] :: [a, b[3 8]] => a',
       [plain[0],('a',0,8,8),('b',8,3,8),('-',11,5,0)])
layout('F s[_ 64] :: [x[7]] => x',[('s',0,64,64),('x',0,7,64),('-',7,57,0)])
layout('F s[16] :: [a, x[_]@3 :: [c[5], d[4]], b[4]@12] => c',
       plain[:3]+[('c',3,5,1),('d',8,4,8)]+plain[3:])
layout('F s[16] :: [x, y] => s{x => f32 "0"}\nf32 _ => (****)',
       [plain[0],('x',0,4,8),('y',4,12,4)])
print('PASS explicit alignment on an open interval, anonymous fields, nested bounds and local constants',dict(stats))

# Compare computed offsets, alignment at nonzero bases, and every gap
# with independent integer arithmetic. Cover naturally aligned products
# as well as rigid record lengths where the elements must be packed.
from math import gcd
import random
rng=random.Random(0x309)
for trial in range(96):
    widths=[rng.randint(1,41) for _ in range(2+trial%5)]
    packed=trial%2==0
    alignments=[1 if packed else 1<<rng.randrange(7) for w in widths]
    base=max(8,max(alignments))
    cursor=0
    names=[]
    rows=[]
    for i,(w,align) in enumerate(zip(widths,alignments)):
        p=(cursor+align-1)//align*align
        if cursor<p:rows.append(('-',cursor,p-cursor,0))
        key=f'k{i}'
        names.append(f'{key}[{w}]' if packed else f'{key}[{w} {align}]')
        rows.append((key,p,w,gcd(p,base)))
        cursor=p+w
    end=cursor if packed else (cursor+base-1)//base*base
    if cursor<end:rows.append(('-',cursor,end-cursor,0))
    head=f's[{end}]' if packed else 's'
    layout(f"F {head} :: [{', '.join(names)}] => k0", [('s',0,end,base)]+rows)
print('PASS generated layouts against integer oracle',dict(stats))

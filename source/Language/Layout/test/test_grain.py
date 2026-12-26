"""Compile and execute RV64I fragments. No Verto parser or emitter in the oracle."""
import random
from check_cpu import code, pick, llvm, stats, Path
from unicorn import Uc, UC_ARCH_RISCV, UC_MODE_RISCV64, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_WRITE
from unicorn.riscv_const import UC_RISCV_REG_PC as PC, UC_RISCV_REG_A0 as A0, UC_RISCV_REG_RA as RA

rng=random.Random(0x3954)
def spelling(v,w):
    return '('+''.join('*' if v>>k&1 else '.' for k in range(w))+')'
def put(old,p,w,new):
    assert 0 <= new < 1<<w
    return (old & ~(((1<<w)-1)<<p)) | new<<p
def cases(n,bits):
    return [0,(1<<bits)-1]+[1<<k for k in range(bits)]+[rng.getrandbits(bits) for _ in range(n)]

# Load at the lowest alignment the declaration allows, including odd pointers.
def check(src, inputs, *, get=None, set_to=None, align=8, trace=None, bounds=32):
    assert (get is None) != (set_to is None)
    blob=code(src)
    m=Uc(UC_ARCH_RISCV,UC_MODE_RISCV64)
    m.mem_map(0x10000,4096)
    m.mem_map(0x20000,8192)
    m.mem_write(0x10000,blob)
    base=0x20100+align//8
    events=[]
    def on_access(cpu,kind,at,n,value,user):
        assert at%n==0 and at>=base and at+n<=base+bounds, (src,at-base,n)
        events.append(('W' if kind==UC_MEM_WRITE else 'R',at-base,n))
    hook=m.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,on_access)
    for i,x in enumerate(inputs):
        # Only the first two cases need hooks. Check the full backing memory
        # after every invocation, including 8 guard bytes on either side.
        if i==2:
            m.hook_del(hook)
        events.clear()
        old=x | (0x5ac8e79dd84faf9b<<256)
        raw=b'12345678'+old.to_bytes(40,'little')
        m.mem_write(base-8,raw)
        m.reg_write(A0,base)
        m.reg_write(RA,0x10ff0)
        m.emu_start(0x10000,0x10ff0,count=2000)
        assert m.reg_read(PC)==0x10ff0,src
        actual=m.reg_read(A0)
        ret=base if set_to else get(x)
        assert actual==ret,(src,x,actual,ret,blob.hex())
        want=set_to(x) if set_to else x
        expected=b'12345678'+want.to_bytes(32,'little')+raw[-8:]
        assert bytes(m.mem_read(base-8,48))==expected,(src,x,want,bytes(m.mem_read(base,16)).hex(),blob.hex())
        if trace is not None and i<2:assert events==trace,(src,events,trace)
        stats['executions']+=1
    return blob

def access(n,write=False):
    return [('R',0,n),('W',0,n)] if write else [('R',0,n)]
def bytes_at(n,write=False):
    return [(op,i,1) for i in range(n) for op in ('RW' if write else 'R')]

# Check every possible initial value of the containing two bytes.
for a in (8,16):
    arg='s[16]' if a==8 else 's[16 16]'
    lhs='F '+arg+' :: [a, x[9]@3, b] => '
    rd,wr=(bytes_at(2),bytes_at(2,True)) if a==8 else (access(2),access(2,True))
    blob=check(lhs+'x',range(65536),get=lambda x:pick(x,3,9),align=a,trace=rd,bounds=2)
    if a==16:llvm(blob,'lhu a0,0(a0)','slli a0,a0,52','srli a0,a0,55')
    else:llvm(blob,'lbu t0,0(a0)','srli t0,t0,3','lbu t5,1(a0)','andi t5,t5,15','slli t5,t5,5','or t0,t0,t5','or a0,t0,x0')
    check(lhs+'s{x => (*..**.*.*)}',range(65536),set_to=lambda x:put(x,3,9,0x159),align=a,trace=wr,bounds=2)
    check(lhs+'Compare x\nCompare\n    (*..**.*.*) => *\n    _ => .',range(65536),
          get=lambda x:int(pick(x,3,9)==0x159),align=a,bounds=2)
    print('PASS every 16-bit input: read, replace, compare, base alignment',a)

items=cases(180,32)
sub='F s[16] :: [a, x[9]@3 :: [c[5], d[4]], b] => '
for name,p,w in [('a',0,3),('x',3,9),('b',12,4),('c',3,5),('d',8,4)]:
    check(sub+name,items,get=lambda x:pick(x,p,w),bounds=2)
    val=0x159&((1<<w)-1)
    check(sub+'s{'+name+' => '+spelling(val,w)+'}',items,set_to=lambda x:put(x,p,w,val),bounds=2)
check(sub+'Hit x\nHit\n    (*..**.*.*) => *\n    _ => .',[v<<3 for v in range(512)],get=lambda x:int(x==0x159<<3))
check(sub+'s{c => (*****)\nd => (....)}',items,set_to=lambda x:put(x,3,9,31))
check('F s[16] :: [a, b] => s{a => b\nb => a}',items,set_to=lambda x:put(x,0,16,((x&255)<<8)|pick(x,8,8)))
src='F s[32] :: [a, x[9]@3 :: [c[5], d[4]], b, y[9]@16] => '
pairs=[(v<<3)|(v<<16) for v in range(512)]+[(v<<3)|((511-v)<<16) for v in range(512)]+items
check(src+'Equal (x,y)\nEqual\n    (#k,#k) => *\n    (_,_) => .',pairs,get=lambda x:int(pick(x,3,9)==pick(x,16,9)))
check(src+'s{x => y\ny => x}',pairs,set_to=lambda x:put(put(x,3,9,pick(x,16,9)),16,9,pick(x,3,9)))
print('PASS recursive split, group edits, comparisons and old-state swaps')

# Match a 16-bit region alternately through two 8-bit fields and one 16-bit field.
both='F s[32] :: [x[16] :: [a[8], b[8]], y[16]] => '
check(both+'s{x => y\ny => x}',items,set_to=lambda x:(x>>16)|((x&65535)<<16))
check(both+'s{a => b\nb => a}',items,set_to=lambda x:put(x,0,16,((x&255)<<8)|pick(x,8,8)))
for a,total,off,b in [(8,32,8,24),(16,48,16,32)]:
    x='x[9]' if a==8 else 'x[9 16]'
    lhs='F s :: [a[3], '+x+', b[4]] => '
    check(lhs+'s{a => (*..)\nx => (*..**.*.*)\nb => (.**.)}',cases(300,total),align=a,
          set_to=lambda v:put(put(put(v,0,3,1),off,9,0x159),b,4,6),bounds=total//8)
    check(lhs+'x',cases(80,total),align=a,get=lambda v:pick(v,off,9),bounds=total//8)
print('PASS internal and tail padding, including stronger alignment')

# Exact transactions and masked subranges at each native width.
for width,op,store in [(8,'lbu','sb'),(16,'lhu','sh'),(32,'lwu','sw'),(64,'ld','sd')]:
    n=width//8
    lhs=f'F s[{width} {width}] :: [x[{width}]] => '
    data=cases(100,width)
    r=check(lhs+'x',data,get=lambda v:v,align=width,bounds=n,trace=access(n))
    llvm(r,f'{op} a0,0(a0)')
    z=check(lhs+'s{x => ('+'.'*width+')}',data,set_to=lambda v:0,align=width,bounds=n,trace=[('W',0,n)])
    llvm(z,f'{store} x0,0(a0)')
    for a in sorted({8,width}):
        inner=width-5
        value=((1<<inner)-1)^2
        f=f'F s[{width} {a}] :: [a, x[{inner}]@3, b] => '
        r=check(f+'x',data,get=lambda v:pick(v,3,inner),align=a,bounds=n,
                trace=access(n) if a==width else bytes_at(n))
        check(f+'s{x => '+spelling(value,inner)+'}',data,align=a,bounds=n,
              set_to=lambda v:put(v,3,inner,value))
    print('PASS natural and split transfer',width)
print('PASS grain',dict(stats))

# A single 64-bit field need not be 64-bit aligned. Its base may only
# admit bytes, halfwords or words. Compare both loads and stores.
for a in [8,16,32,64]:
    for w in [32,64]:
        n=min(a,w)//8
        plan=f'F s[{w} {a}] :: [x[{w}]] => '
        values=cases(80,w)
        check(plan+'x',values,get=lambda v:v,align=a,bounds=w//8,
              trace=[('R',i,n) for i in range(0,w//8,n)])
        val=0xf25bd1438253a0c9&((1<<w)-1)
        check(plan+'s{x => '+spelling(val,w)+'}',values,set_to=lambda _:val,align=a,bounds=w//8,
              trace=[('W',i,n) for i in range(0,w//8,n)])
print('PASS one payload, 8/16/32/64-bit transactions',dict(stats))

# Repartition a packed operand in a helper, plus a nonzero starting
# offset. Both byte views and a single 16-bit span denote the same data.
def example(name):
    return Path('examples',name+'.vt').read_text()
data16=cases(140,16)+[i<<3 for i in range(512)]
for name in ['ReadNine','GetAcross']:
    check(example(name),data16,get=lambda v:pick(v,3,9),bounds=2)
for name,a in [('SetNine',8),('SetSplit',8),('SetAligned',16)]:
    check(example(name),data16,set_to=lambda v:put(v,3,9,0x159),bounds=2,align=a)
check(example('CheckOverlay'),data16,get=lambda v:int(pick(v,3,9)==0x159),bounds=2)
check(example('SwapNine'),items,set_to=lambda v:put(put(v,3,9,pick(v,16,9)),16,9,pick(v,3,9)))
check(example('UpdatePadded'),items,align=16,set_to=lambda v:put(put(put(v,0,3,1),16,9,0x159),32,4,6),bounds=6)
check('F w[16] => Set w\nSet s :: [a, x[9]@3, b] => s{x => (*..**.*.*)}',data16,
      set_to=lambda v:put(v,3,9,0x159),bounds=2)
check('F s[32] :: [p, w[16]@5, q] => Get w\nGet [a, x[9]@3, b] => x',items,
      get=lambda v:pick(v,8,9),bounds=4)
check('F s[16] :: [a, x[9]@3, b] => Classify x\nClassify\n    k[8] => .\n    k[9] => *',
      data16,get=lambda _:1,bounds=2)
print('PASS examples, overlays and helper constraints',dict(stats))

# Independent sweep of every bit offset in a byte and every supported
# scalar width. Vary the origin and base guarantee separately. Check
# both a comparison of the original field and a simultaneous update.
for width in range(1,65):
    for start in range(8):
        p=start+8*((start+width)%4)
        a=8<<((width+2*start)%4)
        n=(p+width+7)//8
        desired=rng.getrandbits(width)
        val=spelling(desired,width)
        head=f'F s[{8*n} {a}] :: [x[{width}]@{p}] => '
        words=cases(2,8*n)
        check(head+'x',words,get=lambda v:pick(v,p,width),bounds=n,align=a)
        check(head+'s{x => '+val+'}',words,set_to=lambda v:put(v,p,width,desired),bounds=n,align=a)
        other=desired^(1<<(width-1))
        # Repeated variables trigger packed comparison for the entire field.
        check(head+f'Same (x,{val})\nSame\n    (#k,#k) => *\n    (_,_) => .',
              [desired<<p,other<<p,put(words[1],p,width,desired)],
              get=lambda v:int(pick(v,p,width)==desired),bounds=n,align=a)
print('PASS widths 1..64 at every bit offset, reads, writes and equality',dict(stats))

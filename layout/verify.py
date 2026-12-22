from check_cpu import code,execute,ex,stats,llvm,pick,assemble,Path,rand
prefix=Path('examples/Read.vt').read_text().split('Read (')[0]
args='(a :: Byte, b :: Byte, c :: Half, d :: Word, e :: Double)'
for i,(name,size,d,load,store) in enumerate(zip('abcde',[8,8,16,32,64],[0,1,2,4,8],['lbu','lbu','lhu','lwu','ld'],['sb','sb','sh','sw','sd'])):
    r=code(prefix+'Read '+args+' => '+name)
    llvm(r,f'{load} a0,{d}(a0)')
    execute(r,project=lambda x:pick(x,d*8,size),tag=name)
    v=code(prefix+'Apply s :: '+args+' => s{'+name+' => 44}')
    llvm(v,'addi t0,zero,44',f'{store} t0,{d}(a0)')
    execute(v,[(d*8,size,44)],tag=name)
    print('field',name,size,'bits, byte',d,load,store,r.hex(' '))
assert ex('Nested')==ex('Two')
execute(ex('Two'),project=lambda x:pick(x,16,16))
execute(ex('Swap'),[(0,8,lambda x:x>>8),(8,8,lambda x:x)],tag='Swap')
execute(ex('Mixed'),[(0,8,lambda x:x>>8),(8,8,lambda x:x),(16,16,0x3434),(32,32,44),(64,64,44)],tag='Mixed',show=16)
execute(ex('Digits'),[(0,8,44),(8,8,44),(16,16,0x3434),(32,24,0x343430)],tag='Digits',show=7)
execute(ex('Single'),project=lambda x:pick(x,3,4))
execute(ex('Flags'),[(0,1,1),(1,3,5)],tag='Flags',show=1)
execute(ex('Cross'),[(8,16,12345)],tag='Cross')
execute(ex('Unaligned'),project=lambda x:pick(x,8,64))
execute(ex('ReadTail'),adv=1,bit=0)
execute(ex('BitTail'),adv=0,bit=3)
llvm(ex('BitTail'),'addi a0,a0,0','addi a1,zero,3')
execute(ex('Third'),project=lambda x:pick(x,128,64))
execute(ex('Set'),[(128,64,44)])
# Refuse invalid declarations, narrowing, unknown sizes, mismatched swaps and overflow.
for bad in ['F ((x) xs) => x','F (x :: Absent) => x','Loop :: Loop\nF (x :: Loop) => x',
    "F (x :: 'Bit) => x",'Var :: .\nVar :: (*, *)\nF (x :: Var) => x',
    'Bits :: ()\nBits :: ((Bit) Bits)\nF (x :: Bits) => x',
    'F ((x :: Bit) xs) => Fail xs\nFail ((a) _) => a','F s :: (a :: Half, b :: Byte) => s{a => b, b => a}',
    'F s :: (x :: Byte) => s{x => 256}','F s :: (x :: Byte) => s{x => -129}',
    'F s :: (x :: Byte) => s{x => i8 128}','F s :: (x :: Byte) => s{x => i16 44}',
    'F s :: (x :: Byte) => s{x => ASCII 44}','F s :: (x :: Half) => s{x => ASCII 1}',
    'F s :: (x :: Byte) => s{x => 4A}','F s :: (x :: Byte) => s{x => Frame}',
    'F (x :: Byte) => 44','F (x :: Byte) => 1','F (x :: Byte) => x\nF (x :: Byte) => x',
    'Huge :: (Double, Bit)\nF (a :: Huge) => a']:
    code(prefix+bad,True)
for n in [0,1,10,44,127,128,255,-128,-1]:
    src=prefix+'Set s :: (x :: Byte) => s{x => '+str(n)+'}'
    execute(code(src),[(0,8,n)],tag=src)
for s in ['1','10','44','044','0044','Frame','12345678']:
    execute(code(prefix+'F (a :: Bit) => ASCII '+s),project=lambda _:int.from_bytes(s.encode(),'little'),tag=s)
for s in ['1','10','44','044','-2049','9223372036854775807','-9223372036854775808']:
    execute(code(prefix+'F (a :: Bit) => i64 '+s),project=lambda _:int(s)%2**64,tag=s)
for s in ['44','Frame']:
    execute(code(prefix+f'F ({s} :: Byte) => {s}'),project=lambda x:x&255,tag='binder '+s)
def decl(name,n):
    return name+' :: ('+', '.join('Bit' for _ in range(n))+')\n'
bit='Bit :: .\nBit :: *\n'
for w in range(1,65):
    tail=code(bit+decl('W',w)+'Tail ((x :: W) xs) => xs')
    execute(tail,adv=w//8,bit=w%8)
    low=(w*3)%8
    layout=bit+decl('W',w)+(decl('L',low) if low else '')
    args='('+('l :: L, ' if low else '')+'x :: W)'
    v=rand.getrandbits(w)
    execute(code(layout+'Choose '+args+' => x'),project=lambda x:pick(x,low,w),tag=(low,w))
    execute(code(layout+'Change s :: '+args+' => s{x => '+str(v)+'}'),[(low,w,v)],tag=(low,w))
for lo,w in [(1,1),(1,3),(3,8),(5,11),(7,16),(4,32),(7,64),(8,64),(16,32)]:
    layout=bit+decl('L',lo)+decl('W',w)
    src=layout+'Swap s :: (x :: L, a :: W, b :: W) => s{a => b, b => a}'
    execute(code(src),[(lo,w,lambda x:pick(x,lo+w,w)),(lo+w,w,lambda x:pick(x,lo,w))],tag=('swap',lo,w))
for pos in range(8):
    for w in [1,3,8,16,32,64]:
        layout=bit+decl("W",w)+(decl("L",pos) if pos else "")
        args="("+("l :: L, " if pos else "")+"x :: W)"
        for value in [0,(1<<w)-1]:
            execute(code(layout+"F s :: "+args+" => s{x => "+str(value)+"}"),[(pos,w,value)],tag=("edge",pos,w,value))
assert assemble(Path('generated/Mixed.s').read_bytes())==ex('Mixed')
stats['LLVM']+=1
for n in [1,2,3,7,8,16,32,64]:
    a=bit+decl("W",n)
    b=a.replace('Bit','Toggle')
    assert code(a+'F (a :: W) => a')==code(b+'F (a :: W) => a')
assert code('Bit :: (., .)\nBit :: (*, *)\nF (a :: Bit) => a')==code(bit+"Two :: (Bit, Bit)\nF (a :: Two) => a")
for path in sorted(Path('examples').glob('*.vt')):
    assert code(path.read_text())==ex(path.stem)
print('PASS',dict(stats))

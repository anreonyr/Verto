"""Layout composition, recutting and projections in the native reader."""
from itertools import permutations
from support import RUN, target
import subprocess
from check_cpu import Path, code, run_case as run, stats


def sample(name):
    return Path('examples', name + '.vt').read_text()


def table(src, bad=False):
    got = subprocess.run([RUN, target('map')], input=src.encode(),
                         capture_output=True, timeout=15)
    assert got.returncode == int(bad) and bool(got.stdout) != bad, (src, got)
    return got.stdout.decode()


def writeback():
    # A result equal in width or shape to the input can still be a pure value.
    # Trap even a redundant store. For edits run_case also checks the pointer.
    prefix = sample('Read').split('Read (')[0]
    inputs = range(256)
    form = '\nForm #v => v'
    for head in ['F x[8] => ', prefix+'F x :: Byte => ']:
        for expr in ['()', '((), ())', 'Form ()']:
            run(head+expr+form, inputs, result=lambda _:0, writes=lambda _:[])
        code(head+'x{x => ()}', True)
        for expr in ['(*.......)', '((*...), (....))', 'Form (*.......)']:
            run(head+expr+form, inputs, result=lambda _:1, writes=lambda _:[])
            run(head+'x{x => '+expr+'}'+form, inputs, edit=lambda _:1,
                writes=lambda _:[(0,1)])
        run(head+'x', inputs, result=lambda x:x, writes=lambda _:[])
        run(head+'x{x => x}', inputs, edit=lambda x:x, writes=lambda _:[])

    def swap(x):
        return (x >> 4) | ((x & 15) << 4)
    for head in ['F s[8] :: [a[4], b[4]] => ',
                 prefix+'F s :: (a :: Nibble, b :: Nibble) => ']:
        for expr in ['(b, a)', 'Form (b, a)']:
            run(head+expr+form, inputs, result=swap, writes=lambda _:[])
            run(head+'s{s => '+expr+'}'+form, inputs, edit=swap)
        run(head+'s{a => b, b => a}', inputs, edit=swap)
        for tail in ['(b)', 'Tail s\nTail ((_) xs) => xs']:
            run(head+tail, inputs, result=lambda x:x>>4, writes=lambda _:[])
        code(head+'s{s => s, a => b}', True)
        code(head+'s{s => (****)}', True)

    # Different cuts can make a scalar result, but individual edits must fit.
    head = prefix+'F s :: (a :: Half, b :: Byte) => '
    run(head+'(b, a)', [0, 0x123456, 0xffffff],
        result=lambda x:(x >> 16) | ((x & 65535) << 8), writes=lambda _:[])
    code(head+'s{a => b, b => a}', True)

    # The root's Form skips the five padding bits in both directions.
    head = 'F s[16] :: [lo[3], 5, hi[8]] => '
    words = range(0,65536,127)
    run(head+'s', words, result=lambda x:(x & 7) | ((x >> 8) << 3), writes=lambda _:[])
    for expr in ['(*.., *..**.*.)', 'Form (*.., *..**.*.)']:
        run(head+'s{s => '+expr+'}'+form, words, edit=lambda x:(x & 248) | 1 | (89 << 8))

    # The tail call edits x. As a nested expression it supplies a value for y.
    head = 'F s[16] :: [x[8], y[8]] => '
    change = '\nChange r :: [a[4], b[4]] => r{a => (****)}'
    run(head+'Change x'+change, words, edit=lambda x:x|15, writes=lambda _:[(0,1)])
    run(head+'s{y => Change x}'+change, words,
        edit=lambda x:(x & 255) | (((x & 240) | 15) << 8))
    code(head+'Change Form x'+change+form, True)
    print('PASS pure Form returns, explicit targets, finite tails, widths, padding and nested edits')


def layout():
    writeback()
    assert table(sample('Nine'))=='s 0 16 8\na 0 3 8\nx 3 9 1\nb 12 4 4\n'
    assert table(sample('NineWrite'))=='s 0 16 8\na 0 3 8\nx 3 9 1\nc 3 5 1\nd 8 4 8\nb 12 4 4\n'
    gap='s 0 16 8\na 0 3 8\n- 3 5 0\nb 8 8 8\n'
    assert table(sample('Gap'))==gap
    assert table(sample('Groups'))=='s 0 16 8\n_ 0 8 8\na 0 3 8\n- 3 5 0\n_ 8 8 8\nb 8 8 8\n'
    assert table('s[16] :: [a[3],5,b[8]]')==gap
    assert table('s[16] :: [[a[3]] [5] [b[8]]]')==gap
    assert table('s[16] :: [a[3],b[8 8]]')==gap
    assert table('s[16] :: [a[3],_[5],b[8]]')==gap.replace('- 3 5 0','_ 3 5 1')
    assert table('s[16] :: [a[3],[5],b[8]]').endswith('- 3 5 0\nb 8 8 8\n')
    assert table('H :: [a[3],5]\nT :: [b[8]]\ns[16] :: [H,T]')==table('H :: [a[3],5]\nT :: [b[8]]\ns[16] :: [[H] [T]]')
    assert table('H :: []\nT :: [a[8]]\ns[8] :: [H T]')=='s 0 8 8\na 0 8 8\n'
    for bad in ['s[16] :: [a,b]', 's[16] :: [a,x[9 8]@3,b]','s[8] :: [a[6],b[5]]',
                's[8] :: [a[4],b[4]@2]']:
        table(bad,True)
    print('PASS layout composition vs concatenation, empty fragment, named and anonymous nested groups, anchors, alignment, explicit and implicit gaps, invalid layouts')
    all16=range(65536)
    all8=range(256)
    run(sample('Nine'), all16, result=lambda x:(x>>3)&511)
    run(sample('NineWrite'),all16,edit=lambda x:(x&~(511<<3))|(345<<3))
    run(sample('Shift'),all16,edit=lambda x:((x&255)<<8)|(x>>8))
    run(sample('Gap'),all16,edit=lambda x:(x&248)|7)
    run(sample('Shared'),all16,result=lambda x:int((x&255)==(x>>8)))
    print('PASS 5 x 65536 actual RV64I executions for read, nested write, swap, preservation of padding, repeated Form')
    run(sample('Views'),all8,edit=lambda x:x|1)
    run(sample('Views').replace('[a[1],1]','[1,a[1]]'),all8,edit=lambda x:x|2)
    run(sample('Pattern'),all8,edit=lambda _:89)
    print('PASS same Site, Size and Form yet two different writebacks, and named Byte pattern, 3 x 256 executions')
    for view,expected in [('@p',0),('$(n,_,_)',1),('$c',1),('#v',0)]:
        src=f'F s[16] :: [a[8],b[8]] => Check (a,b)\nCheck ({view},{view}) => *\nCheck (_,_) => .'
        run(src,[0x102,0x201],result=lambda x:expected)
    f='F s[8] :: [x[4],z[4]] => Use '
    for args in permutations(['((*.),(..))','x','(*...)']):
        src=f+'('+','.join(args)+')'+'\nUse (#v,#v,#v) => Shape v\nUse (_,_,_) => .\nShape (a,b) => .\nShape (a,b,c,d) => *'
        run(src,all8,result=lambda x:int((x&15)==1))
        # The same input re-cut as two pairs. Watch stores as well as bytes.
        split = sample('SplitCommon').split('\n', 1)[1]
        run(f+'('+','.join(args)+')'+'\n'+split, all8,
            result=lambda x:4 if (x&15)==1 else 0, writes=lambda _:[])
        keep = '\nUse (#v,a :: #v,#v) => HasSite a\nUse (_,_,_) => .\nHasSite @_ => *\nHasSite _ => .'
        run(f+'('+','.join(args)+')'+keep, all8,
            result=lambda x:int(args[1]=='x' and (x&15)==1), writes=lambda _:[])
    for src in ['F s[8] :: [a[4],b[4]] => s{a => b,a => a}',
                'F s[8] :: [g[8] :: [a[4],b[4]]] => s{g => g,a => b}']:
        code(src,True)
    print('PASS Site, Size and Cell agree with their own definitions, 6 permutations of triple Form, conflicting edits rejected')
    size=sample('Size')
    run(size,[0,255,65535],result=lambda _:11)
    run(size.replace('Size Form s','Size s'),[0,255,65535],result=lambda _:16)
    run(size.replace('lo[3],5','lo[3],_[5]'),[0,255,65535],result=lambda _:16)
    run(sample('Identity'),all16,result=lambda n:int(n>>8==n&255))
    packed=lambda n:(n&7)|((n>>8)<<3)
    run(sample('Recut'),all16,result=packed)
    run('F s[16] :: [lo[3],5,hi[8]] => Form s\nForm #v => v',all16,result=packed)
    for pattern,val in [('@p',1),('$(n,_,_)',0),('$c',0)]:
        run(f'F s[8] :: [a[3],b[5]] => Test (s,a)\nTest ({pattern},{pattern}) => *\nTest (_,_) => .',
            all8,result=lambda _:val)
    print('PASS recut 8+8 to 3+5+8, physical vs effective widths, same Site and different Size')
    print('PASS total layout executions',stats['executions'])

if __name__ == '__main__':
    layout()

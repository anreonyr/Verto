"""Check machine observations, address alignment, resource limits and diagnostics."""
from pathlib import Path
import random
from host import COMPILER, project
import tempfile
from textwrap import dedent

from .packet import BASE, RW, WINDOW, MASK


def check(condition, *info):
    if not condition:
        raise ValueError(info)


# Default ABI caller-saved registers. Explicit scratch declarations override these.
DEFAULT = {11, 12, 13, 14, 15, 16, *range(18, 28)}
ABI = {10, 17, 28, 29, 30, 31}
R = "['R', (*.*.....)]"
S = "['R', (.**.....)]"


def word(n):
    return '(' + format(n & MASK, '064b').translate(str.maketrans('01', '.*')) + ')'


def octet(n):
    return '(' + format(n, '08b')[::-1].translate(str.maketrans('01', '.*')) + ')'


def source(text):
    return ('\n' + dedent(text).strip() + '\n').encode('ascii')


def program(sites, body, scratch=None):
    signature = f'[{sites}]' if sites else '~'
    extra = '' if scratch is None else ', '+scratch
    return source(f'Platform ~ => [{signature}{extra}]\nMain {body}')


def read(mem, addr, w):
    i = addr-RW
    return int.from_bytes(mem[i:i+w], 'little')


def write(mem, addr, w, val):
    i = addr-RW
    check(i >= 0 and i+w <= len(mem) and i % w == 0, addr, w)
    mem[i:i+w] = (val & MASK).to_bytes(8, 'little')[:w]


def traffic(out):
    return [(ev['access'], ev['address'], ev['width']) for ev in out.trace if 'access' in ev]


class Tests:
    def __init__(self, compile_program, execute, rounds=16):
        self.execute = execute
        self.compile_program = compile_program
        self.rounds = rounds
        self.rng = random.Random(0x56455254)
        self.items = set()
        self.count = 0
        self.rejected = 0

    def build(self, name, src, error=None):
        check(name not in self.items, name)
        self.name = name
        self.code = self.compile_program(src, error)
        self.items.add(name)
        if error:
            self.rejected += 1

    def fixture(self, name, filename):
        source = (Path(__file__).parent / filename).read_bytes()
        self.build(name, source)
        # Only Main is exported. Keep the platform and mapping rules private.
        header, body = source.split(b'\n', 1)
        check(not header, name, 'expected empty external-name row')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'App').mkdir()
            (root / 'Build.vt').write_text(
                'Test ~ => ["App", "Main", [["App", "App", ["Project.vt", "Main"], ~]]]')
            (root / 'App/Project.vt').write_text(f'Main ~ => [["{filename}"], ~, ~, "Main"]')
            (root / 'App' / filename).write_bytes(body)
            image = project(COMPILER, "Test", root)[0]
        check(image == self.code, name, 'different standalone and project images')

    def state(self):
        return ([0]+[self.rng.getrandbits(64) if i!=8 else BASE for i in range(1,32)],
                bytearray(self.rng.randbytes(WINDOW)))

    def verify(self, regs, mem, *, status=0, changed=None, memory=None, scratch=DEFAULT,
               probes=(), accesses=None):
        out = self.execute(self.code, regs, mem, trace=True)
        check(out.status == status, self.name, out.status, status, out.trace[-6:])
        if changed is None:
            changed = {}
        for i in range(32):
            if i not in changed and i in (ABI | scratch):
                continue
            expected = changed.get(i, regs[i]) & MASK
            check(out.regs[i] == expected, self.name, 'x'+str(i), hex(out.regs[i]), hex(expected))
        if memory is None:
            memory = mem
        if out.memory != memory:
            bad = next(i for i, (a,b) in enumerate(zip(out.memory, memory)) if a!=b)
            raise ValueError((self.name, 'memory', bad, out.memory[bad:bad+8].hex(), memory[bad:bad+8].hex()))
        for j, r in enumerate(probes):
            if r is not None:
                check(out.regs[28+j]==out.regs[r] and out.regs[30+j]==r,
                      self.name, 'final probe', j, r, out.regs[28:])
        if accesses is not None:
            check(traffic(out)==accesses, self.name, traffic(out), accesses)
        elif status:
            check(all(a!='write' for a,_,_ in traffic(out)), self.name, 'premature write')
        self.count += 1
        return out

    def pointers(self):
        self.fixture('preserve-pointer', 'Pointer.vt')
        for i in range(self.rounds):
            r, m = self.state()
            old = RW + 8*self.rng.randrange(512) if i else RW
            new = RW + 8*self.rng.randrange(512) if i else RW+4088
            if i==1:
                new = old
            r[9], r[15] = old, new
            out = self.verify(r, m, changed={5:read(m,old,8), 6:read(m,new,8), 9:new},
                              scratch={11,12,13,14}, probes=[5,6],
                              accesses=[('read',old,8),('read',new,8)])
            # Check that the address changed *before* the first physical load.
            changed_at = next(j for j,e in enumerate(out.trace) if e.get('register') == 9)
            first_load = next(j for j,e in enumerate(out.trace) if 'access' in e)
            check(changed_at<first_load, 'old contents were read too soon')
        for old, new in ((RW-8,BASE), (BASE,RW+WINDOW), (BASE+1,BASE), (BASE,BASE+4)):
            r, m = self.state()
            r[9], r[15] = old, new
            self.verify(r,m,changed={9:new},scratch={11,12,13,14},status=3)
        self.fixture('example-dynamic', 'Dynamic.vt')
        self.overlap_cases(8,4,True,False)
        for w in [1,2,4,8]:
            for n in [1,2,4,8]:
                # Exercise both operand orders and mixed static/dynamic descriptions.
                for variable in (True,False):
                    if n>w:
                        continue
                    for rev in (False,True):
                        left = f"['D', #p, {octet(w)}]" if variable else f"['M', (..), {octet(w)}]"
                        right = f"['D', #q, {octet(n)}]"
                        body = f"""[a, b, p, q] =>
    x <- a {{ & => {left} }}
    y <- b {{ & => {right} }}
    [a, b, {"y, x" if rev else "x, y"}]"""
                        self.build(f'overlap-{w}-{n}-{int(variable)}-{int(rev)}',
                                   program(f"{R}, {S}, ['R',(*..*....)], ['R',(..**....)]",body))
                        self.overlap_cases(w,n,variable,rev)
        print('PASS pointer versions, dynamic and mixed overlaps in every aligned lane', self.count)

    def overlap_cases(self, w, n, variable, rev):
        offsets = list(range(0,w,n))
        for index in range(self.rounds + 2*len(offsets) + 4):
            r,m = self.state()
            left = BASE if not variable else RW + w*self.rng.randrange(0,WINDOW//w-1)
            right = left+offsets[(index//2)%len(offsets)]
            if index==0 and variable:
                left = right = RW
            if index==1 and variable:
                left = right = RW+WINDOW-w
            if index%2 == 0:
                shift = 8*(right-left)
                mask = (1 << (8*n))-1
                r[6] = (r[6] & ~mask) | (r[5]>>shift & mask)
            if index>=2*len(offsets):
                right = left+w
            if index>=self.rounds+2*len(offsets):
                right = [RW-1, RW+WINDOW, BASE+1, MASK][index%4]
            r[9],r[12]=left,right
            dest=bytearray(m)
            if right % n or right<RW or right+n>RW+WINDOW:
                status=3
            elif (left<=right<left+w and
                  ((r[5] >> (8*(right-left))) ^ r[6]) & ((1 << (8*n))-1)):
                status=2
            else:
                status=0
                write(dest,left,w,r[5])
                write(dest,right,n,r[6])
            accesses = [('write',left,w),('write',right,n)]
            self.verify(r,m,status=status,memory=dest,probes=[5,6] if not status else [],
                        accesses=[] if status else accesses[::-1] if rev else accesses,
                        scratch=DEFAULT-{12})

    def widths(self):
        for w in (1,2,4,8):
            for k in (-2048,-w,0,2048-w):
                place = f"['M',{word(k)},{octet(w)}]"
                addr = BASE+k
                self.build(f'width-{w}-{k}',program(f'{R}, {place}',
                           "[a,b] => [a { # => #b }, b { # => #a }]"))
                for i in range(self.rounds):
                    r,m=self.state()
                    if i==0:
                        write(m,addr,w,MASK)
                    want=bytearray(m)
                    write(want,addr,w,r[5])
                    self.verify(r,m,changed={5:read(m,addr,w)},memory=want,probes=[5],
                                accesses=[('read',addr,w),('write',addr,w)])
            self.build(f'indirect-width-{w}', program(f"{R}, ['R',(*..*....)]",
                       f"[a,p] => a {{ # => ['?', ['D', #p, {octet(w)}]] }}"))
            for addr in [0, RW-w, RW, BASE, BASE+1, RW+WINDOW-w, RW+WINDOW, MASK]:
                r,m=self.state()
                r[9]=addr
                if addr<w or addr<RW or addr+w>RW+WINDOW or addr%w:
                    self.verify(r,m,status=3,accesses=[])
                else:
                    self.verify(r,m,changed={5:read(m,addr,w)},probes=[5],accesses=[('read',addr,w)])
        for address in [RW, BASE-8, BASE, RW+WINDOW-8]:
            self.build(f'absolute-{address}',program(f"{R}, ['D',{word(address)},(...*....)]", "[a,b] => a { # => #b }"))
            r,m=self.state()
            self.verify(r,m,changed={5:read(m,address,8)},accesses=[('read',address,8)])
        print('PASS zero extension, truncation, absolute and indirect memory, both bounds', self.count)

    def preservation(self):
        for dest in [R, "['R', (*.*.....), 'r']", "['R', (........)]", "['M', (..), (...*....)]", "['M', (..), (...*....), 'r']"]:
            self.build('identity-'+dest,program(dest, '[x] => x'))
            r,m=self.state()
            out=self.verify(r,m,scratch=set(),accesses=[])
            if dest.startswith("['R'"):
                check(out.regs[28]==(0 if dest.endswith(' (........)]') else r[5]),dest,'probe')
        for k in [0,4,7,None]:
            dest = R if k is None else "['M', (..), (...*....)]"
            width={0:8,4:4,7:1,None:8}[k]
            other = R if k is None else f"['M', {word(k)}, {octet(width)}]"
            for rev in [0,1]:
                body=f"[x,y] => [x, y {{ & => {other} }}]" if not rev else f"[x,y] => [y {{ & => {other} }}, x]"
                self.build(f'keep-{k}-{rev}',program(f'{dest}, {S}', body))
                for i in range(self.rounds):
                    r,m=self.state()
                    value = r[5] if k is None else read(m,BASE+k,width)
                    r[6] = value ^ (i%2)
                    self.verify(r,m,status=2*(i%2))
        self.build('old-after-reassignment',program(f'{R}, {S}',
                   "[x,y] => [';', [x { # => #y }], [x, y { # => ['?', &x] }]]"))
        for _ in range(self.rounds):
            r,m=self.state()
            self.verify(r,m,probes=[5,6],accesses=[])
        self.build('prior-and-fresh',program(f"{R}, {S}, ['M', (************************************************************....), (...*....)], ['M', (************************************************************..*.), (.*......)]",
                   """[a,b,old,piece] =>
    changed <- piece { # => #b }
    [';', [changed], [a { # => #old }, b { # => ['?', &old] }]]"""))
        for _ in range(self.rounds):
            r,m=self.state()
            mem=bytearray(m)
            write(mem, BASE-14, 2, r[6])
            self.verify(r,m,changed={5:read(m,BASE-16,8),6:read(mem,BASE-16,8)},memory=mem,
                        accesses=[('read',BASE-16,8),('write',BASE-14,2),('read',BASE-16,8)])
        self.build('multi-phase-version', program(f"{R}, {S}, ['R',(*..*....)], ['M',(..),(...*....)]",
                   """[a,b,c,x] =>
    set <- x { # => #b }
    one <- a { # => (*.*.*.) }
    copy <- c { # => ['?', &x] }
    two <- b { # => ['+', #a, (.*)] }
    [';', [set, one], [';', [copy, two], [a { # => #x }, b { # => #a }]]]"""))
        for _ in range(self.rounds):
            r,m=self.state()
            mem=bytearray(m)
            write(mem,BASE,8,r[6])
            self.verify(r,m,changed={5:read(m,BASE,8),6:r[5],9:r[6]},memory=mem,
                        probes=[5,6],accesses=[('read',BASE,8),('write',BASE,8),('read',BASE,8)])
        print('PASS retained aliases, partial overwrites, fresh versus prior, three phases',self.count)

    def allocation(self):
        self.fixture('remap', 'Remap.vt')
        r,m=self.state()
        out=self.verify(r,m,scratch={13,14},changed={9:r[12],12:r[9]},probes=[9,12],accesses=[])
        check(out.regs[13] in [r[9],r[12]],'expected x13 scratch')
        # Field order, data register numbers and live aliases vary independently.
        for i in range(12):
            d = self.rng.sample([1,3,4,5,6,9,11,12,13,14,15,16,*range(18,28)], 6)
            order = [1,2,0,2] if i%3==0 else [1,0,3,2] if i%3==1 else [2,0,3,1]
            fields = ['elm','oak','ash','bay']
            edits = [f'#{a} => #{fields[b]}' for a,b in zip(fields,order)]
            self.rng.shuffle(edits)
            target = ', '.join(f"['R', {octet(q)}]" for q in d[:4])
            scratch = f'[{octet(7)}, {octet(d[0])}, {octet(d[4])}, {octet(d[4])}, {octet(d[5])}], [{octet(7)}, {octet(d[4])}]'
            code = f"""Platform ~ => [[{target}], {scratch}]
Main incoming => incoming -> Rotate
@Forest [elm, oak, ash, bay]
    Rotate => $ {{ {', '.join(edits)} }}"""
            self.build(f'rotation-{i}',source(code))
            for _ in range(self.rounds):
                r,m=self.state()
                self.verify(r,m,scratch={d[5]},changed={d[j]:r[d[k]] for j,k in enumerate(order)},
                            probes=d[:2],accesses=[])
        self.build('no-scratch-acyclic',program(f"{R}, {S}, ['R',(*..*....)]",
                   "[x,y,z] => [x { # => #y }, y { # => #z }]",'~, ~'))
        r,m=self.state()
        self.verify(r,m,scratch=set(),changed={5:r[6],6:r[9]},probes=[5,6])
        for dest in [R, "['M', (*...), (...*....)]"]:
            body = f"[x,y] => [x {{ & => {dest} }}, y {{ & => {dest} }}]"
            self.build('duplicate-'+dest,program(f'{R}, {S}',body))
            for i in range(self.rounds):
                r,m=self.state()
                r[6]=r[5]^(i%2)
                mem=bytearray(m)
                if dest!=R and i%2==0:
                    write(mem,BASE+8,8,r[5])
                self.verify(r,m,status=2*(i%2),memory=mem)
        print('PASS random layouts, cycles and fan-out, liveness, duplicate destinations', self.count)

    def literals(self):
        for x in [-2**63,-((1<<50)+101),-4096,-2049,-2048,-1,0,1,2047,2048,4095,1<<31,1<<32,1<<63,MASK,
                  *[self.rng.getrandbits(64) for _ in range(8)]]:
            self.build('word-'+str(x),program(R,f"[a] => a {{ # => {word(x)} }}",'~, ~'))
            r,m=self.state()
            out=self.verify(r,m,changed={5:x},scratch=set(),probes=[5],accesses=[])
            if -2048<=x<=2047:
                check(out.trace[0] == dict(register=5, value=x & MASK), x, out.trace[:2])
        self.fixture('user-word-form', 'Numbers.vt')
        r,m=self.state()
        self.verify(r,m,changed={5:114514,6:0xFEDCBA9876543210},probes=[5,6],accesses=[])
        self.build('addition',program(f"{R}, {S}, ['M', (..), (..*.....)]",
                   """[a,b,x] =>
    one <- ['+', #a, (.*)]
    two <- ['+', #x, (*****************************************************..**.**....)]
    [a { # => one }, b { # => ['+', two, #b] }, x { # => one }]"""))
        for i in range(self.rounds):
            r,m=self.state()
            if not i: r[5]=MASK
            mem=bytearray(m)
            write(mem,BASE,4,r[5]+1)
            self.verify(r,m,memory=mem,changed={5:r[5]+1,6:read(m,BASE,4)+18446744073709550000+r[6]},
                        probes=[5,6],accesses=[('read',BASE,4),('write',BASE,4)])
        print('PASS immediates, user Decimal/Hex rules, addition and wrapping',self.count)

    def branches(self):
        self.fixture('branch-repeat', 'Compare.vt')
        for i in range(self.rounds):
            r,m=self.state()
            if not i: r[5]=0
            r[6]=r[5]^(i%2)
            self.verify(r,m,changed={9:7 if i%2==0 else 13},probes=[9],accesses=[])
        self.build('nested-priority',source("""
            Platform ~ => [[['R',(*.*.....)], ['R',(.**.....)], ['R',(*..*....)], ['M',(*...),(...*....)]]]
            Main [a,b,d,m] => d { # => Choose [a,b,m] }
            Choose [#x,#x,_] => (*.*.*.)
            Choose [#(................................................................),_,_] => (*..*)
            Choose [#(*.*),_,_] => (*****)
            Choose [#(.............................................................*.*),_,_] => (**.**)
            Choose [_,_,#value] => value
        """))
        for x,y in [(0,0),(0,9),(5,5),(5,0),(7,8),(MASK,19),(MASK,MASK)]:
            r,m=self.state()
            r[5],r[6]=x,y
            expected = 42 if x==y else 9 if x==0 else 27 if x==5 else read(m,BASE+8,8)
            self.verify(r,m,changed={9:expected},probes=[9],accesses=[] if x==y or x in (0,5) else [('read',BASE+8,8)])
        self.build('candidate-fault',source("""
            Platform ~ => [[['R',(*.*.....)], ['R',(.**.....)], ['R',(*..*....)]]]
            Main [a,b,d] => d { # => Value [a,b] }
            Value [#x,#x] => Fault ~
            Value _ => (**..)
            Fault [_] => (**...**)
        """))
        for x,y in [(12,12),(12,13)]:
            r,m=self.state()
            r[5],r[6]=x,y
            self.verify(r,m,status=18 if x==y else 0,changed={} if x==y else {9:12},accesses=[])
        self.build('conditional-location',source("""
            Platform ~ => [[['R',(*.*.....)], ['R',(.**.....)], 'n']]
            Main [x,y,z] => Pick [x,y,z]
            Pick [a :: #(................................................................),b,_] => [a,b]
            Pick [a,b,missing] => [a { # => #missing }, b]
        """))
        for x in [0,1,MASK]:
            r,m=self.state()
            r[5]=x
            self.verify(r,m,status=12 if x else 0,accesses=[])
        self.build('conditional-pointer',source("""
            Platform ~ => [[['R',(*.*.....)], ['R',(.**.....)], ['R',(*..*....)]]]
            Main [x,y,p] => y { # => Choose [x,p] }
            Choose [#(................................................................),_] => (****.**)
            Choose [_,#address] => ['?', ['D',address,(...*....)]]
        """))
        for x,p in [(0,0),(0,BASE),(0,BASE+1),(2,BASE),(2,0),(2,BASE+1)]:
            r,m=self.state()
            r[5],r[9]=x,p
            if x and p!=BASE:
                self.verify(r,m,status=3,accesses=[])
            else:
                self.verify(r,m,changed={6:123 if not x else read(m,p,8)},probes=[6],
                            accesses=[] if x==0 else [('read',p,8)])
        self.build('deep-repeat',source("""
            Platform ~ => [[['M',(*************************************************************...),(...*....)], ['R',(*.*.....)], ['R',(.**.....)], ['R',(*..*....)]]]
            Main [a,b,c,d] =>
                one <- Cell { 'x' [[#a : #b], (*.*)] }
                two <- Cell { 'x' [[#c : #c], (*.*)] }
                Pack [d, Result [one,two]]
            Result [u,u] => [(.*)]
            Result _ => [(*.)]
            Pack [x,[a]] => x { # => a }
        """))
        for l, rvalue, n in [(0,0,0),(1,2,2),(2,1,2),(2,2,2)]:
            r,m=self.state()
            r[5],r[6]=rvalue,n
            write(m,BASE-8,8,l)
            self.verify(r,m,changed={9:1 if l==rvalue==n else 2},probes=[9],
                        accesses=[('read',BASE-8,8)])
        self.build('location-select',source("""
            Platform ~ => [['v','o']]
            Location 'v' => ['R',(*.*.....)]
            Location 'o' => ['R',(.**.....)]
            Location ['*',(................................................................)] => ['M',(*************************************************************...),(...*....)]
            Location ['*',_] => ['M',(*...),(...*....)]
            Main [v,d] => d { # => ['?', ['*',#v]] }
        """))
        for x in [0,1,9]:
            r,m=self.state()
            r[5]=x
            p=BASE+8 if x else BASE-8
            self.verify(r,m,changed={6:read(m,p,8)},accesses=[('read',p,8)])
        self.build('local-single-match',source("""
            Platform ~ => [[['R', (*.*.....)], ['R', (.**.....)]]]
            Main [a, b] =>
                (................................................................) <- #a
                b { # => (***) }
            Main _ => Cell { ['R',(.**.....)] (*...) }
        """))
        for x in [0,9]:
            r,m=self.state()
            r[5]=x
            self.verify(r,m,changed={} if x else {6:7},accesses=[])
        print('PASS runtime equality, branch order, faults, delayed access, dynamic target rules',self.count)

    def sites(self):
        # Same leaf order, different branching. The logic is byte-identical
        # across both maps. A physical alias must not imply Tree equality.
        logic = """
Main data => Inspect data
Inspect [&s,&s,_,_,d] => d { # => (**...**) }
Inspect [x,y,n,z,d] =>
    ~ <- &n
    'Z' <- &z
    [d { # => ['+', #x, #y] }, n { # => #z }]
"""
        for dest in [5,7]:
            self.build('shape-alias-'+str(dest), source(f"""Platform ~ => [[[['d' : 'e'], 'f'], ['d', ['e' : 'f']], ~, 'Z', 'D']]
Location [['d' : 'e'], 'f'] => ['R', (*.*.....)]
Location ['d', ['e' : 'f']] => ['R', {octet(dest)}]
Location ~ => ['M', (***********************************************************.*...), (...*....)]
Location 'Z' => ['R', (.**.....)]
Location 'D' => ['R', (*..*....)]
"""+logic))
            for _ in range(self.rounds):
                r,m=self.state()
                mem=bytearray(m)
                write(mem,BASE-24,8,r[6])
                self.verify(r,m,memory=mem,changed={9:r[5]+r[dest]},probes=[9],
                            accesses=[('write',BASE-24,8)])
        self.build('same-form-aliased', source("""
            Platform ~ => [['L', 'R', 'O']]
            Location 'L' => ['M', (..), (...*....)]
            Location 'R' => ['M', (..), (...*....)]
            Location 'O' => ['R', (*.*.....)]
            Main [#x,#x,o] => o { # => (****.**) }
            Main _ => Fault ~
            Fault [_] => ~
        """))
        r,m=self.state()
        self.verify(r,m,changed={5:123},probes=[5],accesses=[])
        self.build('unobserved-site', source("""
            Platform ~ => [['A', 'B', 'C']]
            Location 'B' => ['R',(.**.....),'w']
            Location 'C' => ['R',(*.*.....)]
            Location 'A' => Fault ~
            Main [a,b,c] =>
                ignored <- Read a
                x <- Cell { &a Fault ~ }
                y <- Cell { &c (***.) }
                [Select [x, y], b { # => (***) }]
            Select [&'A',z] => z
            Select [#f,z] => z { # => f }
            Read z => #z
            Fault [_] => ~
        """))
        self.verify(r,m,changed={5:14,6:7},accesses=[])
        self.build('read-zero',program("['R',(........)], "+R,"[a,b] => b { # => #a }"))
        self.verify(r,m,changed={5:0},probes=[5],accesses=[])
        self.build('keep-write-only',program("['M',(..),(...*....),'w']", "[x] => x { # => (***) }"))
        dest=bytearray(m)
        write(dest,BASE,8,7)
        self.verify(r,m,memory=dest,accesses=[('write',BASE,8)])
        print('PASS arbitrary sites, independent mappings, unobserved operations',self.count)

    def constraints(self):
        self.fixture('operation-specific', 'Access.vt')
        for _ in range(self.rounds):
            r,m=self.state()
            dest=bytearray(m)
            write(dest,BASE-8,8,r[5])
            self.verify(r,m,changed={6:read(m,BASE-8,4)},memory=dest,scratch={12},probes=[6],
                        accesses=[('read',BASE-8,4),('write',BASE-8,8)])
        self.build('forbidden-operation', source("""
            Platform ~ => [['a','b']]
            Access ['r','a'] => ['R',(*.*.....)]
            Access ['r','b'] => ['R',(.**.....)]
            Main [a,b] => a { # => #b }
        """), 'E02')
        self.build('field-choice',source("""
            Platform ~ => [[['R',(*.*.....)],['R',(.**.....)]]]
            Main [a,b] => a { # => ['?', ['M', Offset (#b), Width (#b)]] }
            Offset (................................................................) => (*************************************************************...)
            Offset _ => (*...)
            Width (...............................................................*) => (..*.....)
            Width _ => (...*....)
        """))
        for x in [0,1,2,MASK]:
            r,m=self.state()
            r[6]=x
            addr=BASE+8 if x else BASE-8
            w=4 if x==1 else 8
            self.verify(r,m,changed={5:read(m,addr,w)},accesses=[('read',addr,w)])
        self.build('conflict-in-one-arm',source("""
            Platform ~ => [[['R',(*.*.....)],['R',(.**.....)]]]
            Main [#(................................................................),b] => [b { # => (.*) }, b { # => (*.) }]
            Main [a,b] => [a,b]
        """))
        for x in [0,1]:
            r,m=self.state()
            r[5]=x
            self.verify(r,m,status=2 if x==0 else 0,accesses=[])
        for reg in [10,17,28,29,30,31]:
            self.build(f'reserved-{reg}',program(R,'_ => ~',f'~, [{octet(reg)}]'),'E03')
        tests=[
            ('pair-constants','[a { # => (*.*.*.) }, b { # => (*....) }]',lambda r:{5:42,6:16}),
            ('two-sources',"a { # => ['+',#a,#b] }",lambda r:{5:r[5]+r[6]}),
            ('displaced',"[a { # => (*.*) }, b { # => #a }]",lambda r:{5:5,6:r[5]}),
            ('commuted',"a { # => ['+',(****************************************************************),#a] }",lambda r:{5:r[5]-1}),
            ('large-and-small',"[a { # => (*...............................................................) }, b { # => (.*) }]",lambda r:{5:1<<63,6:1}),
        ]
        for name,expr,want in tests:
            self.build(name,program(f'{R}, {S}','[a,b] => '+expr,'~, ~'))
            for _ in range(self.rounds):
                r,m=self.state()
                self.verify(r,m,scratch=set(),changed=want(r),accesses=[])
        self.build('zero-store',program("['M',(..),(...*....)]",'[x] => x { # => (..) }','~, ~'))
        r,m=self.state()
        mem=bytearray(m)
        write(mem,BASE,8,0)
        self.verify(r,m,memory=mem,scratch=set(),accesses=[('write',BASE,8)])
        # Sixteen separately demanded stores force a guard more than 4 KiB
        # from the failure exit. All three paths are verified, in particular
        # no stores execute after an invalid pointer or a disagreement.
        outputs=', '.join("Cell { ['D', #p, (...*....)] #"+x+' }' for x in 'ab'*8)
        self.build('distant-failure',program(f"{R}, {S}, ['R',(*..*....)]",'[a,b,p] => ['+outputs+']'))
        check(len(self.code)>4096,'case no longer exercises distant guards')
        for status in [0,2,3]:
            r,m=self.state()
            r[9]=BASE+(status==3)
            r[6]=r[5]^(status==2)
            dest=bytearray(m)
            if not status:
                write(dest,BASE,8,r[5])
            self.verify(r,m,status=status,memory=dest)
        print('PASS access rules, restricted register pools and distant failure targets',self.count)

    def diagnostics(self):
        for name,src,err in [
            ('entry-structure',source("Platform ~ => (*.)\nMain _ => ~"),'E01'),
            ('bad-sites',source("Platform ~ => [*]\nMain _ => ~"),'E01'),
            ('bad-scratch',program(R,'[x] => x','[(...***..)], ~'),'E01'),
            ('bad-live',program(R,'[x] => x','~, [(........*)]'),'E01'),
            ('missing-site',program("'X'",'[x] => x { # => (.*) }'),'E02'),
            ('unmapped-read',program(R+", 'z'",'[x,z] => x { # => #z }'),'E02'),
            ('missing-arm',source("Platform ~ => [['b']]\nLocation 'a' => ['R',(*.*.....)]\nMain [b] => b { # => (.*) }"),'E02'),
            ('forbidden-read',program(R+", ['M',(..),(...*....),'w']", '[x,b] => x { # => #b }'),'E03'),
            ('forbidden-read-reg',program(R+", ['R',(.**.....),'w']", '[x,b] => x { # => #b }'),'E03'),
            ('forbidden-move',program(R+", ['R',(*.*.....),'r']", '[x,b] => b { # => #x }'),'E03'),
            ('restore-to-ro',program("['R',(*.*.....),'r'], "+R, "[x,b] => [';', [b { # => (.*) }], x]"),'E03'),
            ('bad-permission',program("['M',(*...),(...*....),'z']", '[x] => x { # => (.*) }'),'E03'),
            ('same-reg',program(R, '[x] => [x { # => (.*) }, x { # => (*.) }]'),'E04'),
            ('same-address',program("['R',(*..*....)]", "[p] => [Cell { ['D', #p, (.*......)] (**.*) }, Cell { ['D', #p, (*.......)] (***.) }]"),'E04'),
            ('no-free-cycle',program(R+', '+S,'[x,y] => [x { # => #y },y { # => #x }]','[(***.....),(***.....),(...*....),(*.*.....)], [(***.....)]'),'E05'),
            ('no-free-copy',program("['M',(..),(...*....)], ['M',(*...),(...*....)]",'[x,y] => y { # => #x }','[(***.....)], [(***.....)]'),'E05'),
            ('no-free-prior',program(R+', '+S,"[x,y] => [';', x { # => #y }, y { # => #x }]",'~, ~'),'E05'),
            ('exhausted',source("Platform ~ => [~]\nMain _ => Miss ~\nMiss [_] => ~"),'E08'),
        ]:
            self.build('reject-'+name,src,err)
        for num in [0,2,8,10,17,28,29,30,31,32,256,333]:
            self.build('reject-reg-'+str(num),program(f"['R',{octet(num)}]",'[x] => x { # => (.*) }'),'E03')
        for i,site in enumerate(["['R', (*.*.....), 'r']", "['M',(..),(...*....),'r']", "['D',(*.........................),(.*......),'r']"]):
            self.build('reject-ro-'+str(i), program(site, '[x] => x { # => (.*) }'),'E03')
        for i,site in enumerate(["['M',(****************************************************.***********),(*.......)]", "['M',(*...........),(*.......)]", "['M',(****************************************************************),(.*......)]", "['M',(*..),(...*....)]",
                                 "['M',(..),(**......)]", "['M',(..),(........)]", "['M',(..),(*...*...*)]", "['M',(..),[(*...)]]",
                                 "['D',(*************************),(*.......)]", "['D',(*............*............),(*.......)]", "['D',(*........................*),(..*.....)]"]):
            self.build('reject-offset-'+str(i),program(site,'[x] => x { # => (..) }'),'E06')
        for i,form in enumerate(['(' + '.'*65 + ')', '(' + '*'*66 + ')', '[(**)]', '[.,(**)]',
                                 '[. : *]', '[~]', '~', '[.,A]', 'A']):
            self.build('reject-literal-'+str(i),
                       program(R,'[x] => x { # => '+form+' }\nF !A => ~'),'E07')
        # Each lane in the static case has a compatible control and a one-bit conflict.
        val=0xE281A3C4D5B6F178
        for w in [1,2,4,8]:
            for k in range(0,8,w):
                for reverse in [0,1]:
                    for mismatch in [0,1]:
                        right = (val >> (8*k)) ^ mismatch
                        tags = [f"Cell {{ ['M',(*************************************************************...),(...*....)] {word(val)} }}", f"Cell {{ ['M',{word(k-8)},{octet(w)}] {word(right)} }}"]
                        if reverse: tags.reverse()
                        self.build(f'lane-{w}-{k}-{reverse}-{mismatch}',
                                   program('', '~ => ['+', '.join(tags)+']'), 'E04' if mismatch else None)
                        if not mismatch:
                            r,m=self.state()
                            expected=bytearray(m)
                            write(expected,BASE-8,8,val)
                            self.verify(r,m,memory=expected)
        print('PASS diagnostic, status 1 and zero output for',self.rejected,'invalid programs')


def verify(compile_program, execute):
    t = Tests(compile_program, execute)
    for exercise in (t.pointers, t.widths, t.preservation, t.allocation, t.literals,
                     t.branches, t.sites, t.constraints, t.diagnostics):
        exercise()
    print('PASS', len(t.items), 'sources,', t.count, 'state executions,',
          t.rejected, 'compile-time rejections')

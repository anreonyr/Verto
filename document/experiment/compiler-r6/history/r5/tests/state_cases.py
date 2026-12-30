#!/usr/bin/env python3
"""Check the public platform on new Verto sources, all byte lanes and full states."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import secrets
from textwrap import dedent

from machine import (BASE, ROOT, RW, WINDOW, check, compile_source, execute)
from rvstate import MASK

# Default ABI caller-saved registers. Explicit scratch declarations override these.
DEFAULT = {11, 12, 13, 14, 15, 16, *range(18, 28)}
ABI = {10, 17, 28, 29, 30, 31}
R = "['R', 5]"
S = "['R', 6]"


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
    def __init__(self, args):
        self.args = args
        self.rng = random.Random(args.seed)
        self.items = {}
        self.count = 0
        self.rejected = 0

    def build(self, name, src, error=None):
        check(name not in self.items, name)
        self.name = name
        self.code, stats = compile_source(self.args.guest.resolve(), self.args.compiler.resolve(), src, error)
        self.info = dict(source=src.decode(), compile=stats, runs=0, statuses={})
        self.items[name] = self.info
        if error:
            self.rejected += 1

    def state(self):
        return ([0]+[self.rng.getrandbits(64) if i!=8 else BASE for i in range(1,32)],
                bytearray(self.rng.randbytes(WINDOW)))

    def verify(self, regs, mem, *, status=0, changed=None, memory=None, scratch=DEFAULT,
               probes=(), accesses=None):
        out = execute(self.code, regs, mem, trace=True)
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
        self.info['runs'] += 1
        key = str(status)
        if key not in self.info['statuses']:
            self.info['statuses'][key] = dict(runs=0, first_trace=out.trace, registers=regs,
                                               initial_ram_sha256=hashlib.sha256(mem).hexdigest(),
                                               final_ram_sha256=hashlib.sha256(out.memory).hexdigest())
        self.info['statuses'][key]['runs'] += 1
        return out

    def pointers(self):
        self.build('preserve-pointer', (ROOT/'examples/Pointer.vt').read_bytes())
        for i in range(self.args.rounds):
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
            changed_at = next(j for j,e in enumerate(out.trace) if e['asm'].startswith('addi x9,'))
            first_load = next(j for j,e in enumerate(out.trace) if 'access' in e)
            check(changed_at<first_load, 'old contents were read too soon')
        for old, new in ((RW-8,BASE), (BASE,RW+WINDOW), (BASE+1,BASE), (BASE,BASE+4)):
            r, m = self.state()
            r[9], r[15] = old, new
            self.verify(r,m,changed={9:new},scratch={11,12,13,14},status=3)
        self.build('example-dynamic',(ROOT/'examples/Dynamic.vt').read_bytes())
        self.overlap_cases(8,4,True,False)
        for w in [1,2,4,8]:
            for n in [1,2,4,8]:
                # Exercise both operand orders and mixed static/dynamic descriptions.
                for variable in (True,False):
                    if n>w:
                        continue
                    for rev in (False,True):
                        left = f"['D', #p, {w}]" if variable else f"['M', 0, {w}]"
                        right = f"['D', #q, {n}]"
                        body = f"""[a, b, p, q] =>
    x <- a {{ & => {left} }}
    y <- b {{ & => {right} }}
    [a, b, {"y, x" if rev else "x, y"}]"""
                        self.build(f'overlap-{w}-{n}-{int(variable)}-{int(rev)}',
                                   program(f"{R}, {S}, ['R',9], ['R',12]",body))
                        self.overlap_cases(w,n,variable,rev)
        print('PASS pointer versions, dynamic and mixed overlaps in every aligned lane', self.count)

    def overlap_cases(self, w, n, variable, rev):
        offsets = list(range(0,w,n))
        for index in range(self.args.rounds + 2*len(offsets) + 4):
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
            if index>=self.args.rounds+2*len(offsets):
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
                place = f"['M',{k},{w}]"
                addr = BASE+k
                self.build(f'width-{w}-{k}',program(f'{R}, {place}',
                           "[a,b] => [a { # => #b }, b { # => #a }]"))
                for i in range(self.args.rounds):
                    r,m=self.state()
                    if i==0:
                        write(m,addr,w,MASK)
                    want=bytearray(m)
                    write(want,addr,w,r[5])
                    self.verify(r,m,changed={5:read(m,addr,w)},memory=want,probes=[5],
                                accesses=[('read',addr,w),('write',addr,w)])
            self.build(f'indirect-width-{w}', program(f"{R}, ['R',9]",
                       f"[a,p] => a {{ # => ['?', ['D', #p, {w}]] }}"))
            for addr in [0, RW-w, RW, BASE, BASE+1, RW+WINDOW-w, RW+WINDOW, MASK]:
                r,m=self.state()
                r[9]=addr
                if addr<w or addr<RW or addr+w>RW+WINDOW or addr%w:
                    self.verify(r,m,status=3,accesses=[])
                else:
                    self.verify(r,m,changed={5:read(m,addr,w)},probes=[5],accesses=[('read',addr,w)])
        for address in [RW, BASE-8, BASE, RW+WINDOW-8]:
            self.build(f'absolute-{address}',program(f"{R}, ['D',{address},8]", "[a,b] => a { # => #b }"))
            r,m=self.state()
            self.verify(r,m,changed={5:read(m,address,8)},accesses=[('read',address,8)])
        print('PASS zero extension, truncation, absolute and indirect memory, both bounds', self.count)

    def preservation(self):
        for dest in [R, "['R', 5, 'r']", "['R', 0]", "['M', 0, 8]", "['M', 0, 8, 'r']"]:
            self.build('identity-'+dest,program(dest, '[x] => x'))
            r,m=self.state()
            out=self.verify(r,m,scratch=set(),accesses=[])
            if dest.startswith("['R'"):
                check(out.regs[28]==(0 if dest.endswith(' 0]') else r[5]),dest,'probe')
        for k in [0,4,7,None]:
            dest = R if k is None else "['M', 0, 8]"
            width={0:8,4:4,7:1,None:8}[k]
            other = R if k is None else f"['M', {k}, {width}]"
            for rev in [0,1]:
                body=f"[x,y] => [x, y {{ & => {other} }}]" if not rev else f"[x,y] => [y {{ & => {other} }}, x]"
                self.build(f'keep-{k}-{rev}',program(f'{dest}, {S}', body))
                for i in range(self.args.rounds):
                    r,m=self.state()
                    value = r[5] if k is None else read(m,BASE+k,width)
                    r[6] = value ^ (i%2)
                    self.verify(r,m,status=2*(i%2))
        self.build('old-after-reassignment',program(f'{R}, {S}',
                   "[x,y] => [';', [x { # => #y }], [x, y { # => ['?', &x] }]]"))
        for _ in range(self.args.rounds):
            r,m=self.state()
            self.verify(r,m,probes=[5,6],accesses=[])
        self.build('prior-and-fresh',program(f"{R}, {S}, ['M', -16, 8], ['M', -14, 2]",
                   """[a,b,old,piece] =>
    changed <- piece { # => #b }
    [';', [changed], [a { # => #old }, b { # => ['?', &old] }]]"""))
        for _ in range(self.args.rounds):
            r,m=self.state()
            mem=bytearray(m)
            write(mem, BASE-14, 2, r[6])
            self.verify(r,m,changed={5:read(m,BASE-16,8),6:read(mem,BASE-16,8)},memory=mem,
                        accesses=[('read',BASE-16,8),('write',BASE-14,2),('read',BASE-16,8)])
        self.build('multi-phase-version', program(f"{R}, {S}, ['R',9], ['M',0,8]",
                   """[a,b,c,x] =>
    set <- x { # => #b }
    one <- a { # => 42 }
    copy <- c { # => ['?', &x] }
    two <- b { # => ['+', #a, 1] }
    [';', [set, one], [';', [copy, two], [a { # => #x }, b { # => #a }]]]"""))
        for _ in range(self.args.rounds):
            r,m=self.state()
            mem=bytearray(m)
            write(mem,BASE,8,r[6])
            self.verify(r,m,changed={5:read(m,BASE,8),6:r[5],9:r[6]},memory=mem,
                        probes=[5,6],accesses=[('read',BASE,8),('write',BASE,8),('read',BASE,8)])
        print('PASS retained aliases, partial overwrites, fresh versus prior, three phases',self.count)

    def allocation(self):
        self.build('remap',(ROOT/'examples/Remap.vt').read_bytes())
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
            target = ', '.join(f"['R', {q}]" for q in d[:4])
            scratch = f'[7, {d[0]}, {d[4]}, {d[4]}, {d[5]}], [7, {d[4]}]'
            code = f"""Platform ~ => [[{target}], {scratch}]
Main incoming => incoming -> Rotate
@Forest [elm, oak, ash, bay]
    Rotate => $ {{ {', '.join(edits)} }}"""
            self.build(f'rotation-{i}',source(code))
            for _ in range(self.args.rounds):
                r,m=self.state()
                self.verify(r,m,scratch={d[5]},changed={d[j]:r[d[k]] for j,k in enumerate(order)},
                            probes=d[:2],accesses=[])
        self.build('no-scratch-acyclic',program(f"{R}, {S}, ['R',9]",
                   "[x,y,z] => [x { # => #y }, y { # => #z }]",'~, ~'))
        r,m=self.state()
        self.verify(r,m,scratch=set(),changed={5:r[6],6:r[9]},probes=[5,6])
        for dest in [R, "['M', 8, 8]"]:
            body = f"[x,y] => [x {{ & => {dest} }}, y {{ & => {dest} }}]"
            self.build('duplicate-'+dest,program(f'{R}, {S}',body))
            for i in range(self.args.rounds):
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
            self.build('word-'+str(x),program(R,f"[a] => a {{ # => {x} }}",'~, ~'))
            r,m=self.state()
            out=self.verify(r,m,changed={5:x},scratch=set(),probes=[5],accesses=[])
            if -2048<=x<=2047:
                check(out.trace[0]['asm']==f'addi x5,x0,{x}', x, out.trace[:2])
        self.build('user-word-form',(ROOT/'examples/Numbers.vt').read_bytes())
        r,m=self.state()
        self.verify(r,m,changed={5:114514,6:0xFEDCBA9876543210},probes=[5,6],accesses=[])
        self.build('addition',program(f"{R}, {S}, ['M', 0, 4]",
                   """[a,b,x] =>
    one <- ['+', #a, 1]
    two <- ['+', #x, 18446744073709550000]
    [a { # => one }, b { # => ['+', two, #b] }, x { # => one }]"""))
        for i in range(self.args.rounds):
            r,m=self.state()
            if not i: r[5]=MASK
            mem=bytearray(m)
            write(mem,BASE,4,r[5]+1)
            self.verify(r,m,memory=mem,changed={5:r[5]+1,6:read(m,BASE,4)+18446744073709550000+r[6]},
                        probes=[5,6],accesses=[('read',BASE,4),('write',BASE,4)])
        print('PASS immediates, user Decimal/Hex rules, addition and wrapping',self.count)

    def branches(self):
        self.build('branch-repeat',(ROOT/'examples/Compare.vt').read_bytes())
        for i in range(self.args.rounds):
            r,m=self.state()
            if not i: r[5]=0
            r[6]=r[5]^(i%2)
            self.verify(r,m,changed={9:7 if i%2==0 else 13},probes=[9],accesses=[])
        self.build('nested-priority',source("""
            Platform ~ => [[['R',5], ['R',6], ['R',9], ['M',8,8]]]
            Main [a,b,d,m] => d { # => Choose [a,b,m] }
            Choose [#x,#x,_] => 42
            Choose [#0,_,_] => 9
            Choose [#05,_,_] => 31
            Choose [#5,_,_] => 27
            Choose [_,_,#value] => value
        """))
        for x,y in [(0,0),(0,9),(5,5),(5,0),(7,8),(MASK,19),(MASK,MASK)]:
            r,m=self.state()
            r[5],r[6]=x,y
            expected = 42 if x==y else 9 if x==0 else 27 if x==5 else read(m,BASE+8,8)
            self.verify(r,m,changed={9:expected},probes=[9],accesses=[] if x==y or x in (0,5) else [('read',BASE+8,8)])
        self.build('candidate-fault',source("""
            Platform ~ => [[['R',5], ['R',6], ['R',9]]]
            Main [a,b,d] => d { # => Value [a,b] }
            Value [#x,#x] => Fault ~
            Value _ => 12
            Fault [_] => 99
        """))
        for x,y in [(12,12),(12,13)]:
            r,m=self.state()
            r[5],r[6]=x,y
            self.verify(r,m,status=18 if x==y else 0,changed={} if x==y else {9:12},accesses=[])
        self.build('conditional-location',source("""
            Platform ~ => [[['R',5], ['R',6], 'n']]
            Main [x,y,z] => Pick [x,y,z]
            Pick [a :: #0,b,_] => [a,b]
            Pick [a,b,missing] => [a { # => #missing }, b]
        """))
        for x in [0,1,MASK]:
            r,m=self.state()
            r[5]=x
            self.verify(r,m,status=12 if x else 0,accesses=[])
        self.build('conditional-pointer',source("""
            Platform ~ => [[['R',5], ['R',6], ['R',9]]]
            Main [x,y,p] => y { # => Choose [x,p] }
            Choose [#0,_] => 123
            Choose [_,#address] => ['?', ['D',address,8]]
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
            Platform ~ => [[['M',-8,8], ['R',5], ['R',6], ['R',9]]]
            Main [a,b,c,d] =>
                one <- Cell { 'x' [[#a : #b], 5] }
                two <- Cell { 'x' [[#c : #c], 5] }
                Pack [d, Result [one,two]]
            Result [u,u] => [1]
            Result _ => [2]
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
            Location 'v' => ['R',5]
            Location 'o' => ['R',6]
            Location ['*',0] => ['M',-8,8]
            Location ['*',_] => ['M',8,8]
            Main [v,d] => d { # => ['?', ['*',#v]] }
        """))
        for x in [0,1,9]:
            r,m=self.state()
            r[5]=x
            p=BASE+8 if x else BASE-8
            self.verify(r,m,changed={6:read(m,p,8)},accesses=[('read',p,8)])
        self.build('local-single-match',source("""
            Platform ~ => [[['R', 5], ['R', 6]]]
            Main [a, b] =>
                0 <- #a
                b { # => 7 }
            Main _ => Cell { ['R',6] 8 }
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
Inspect [&s,&s,_,_,d] => d { # => 99 }
Inspect [x,y,n,z,d] =>
    ~ <- &n
    'Z' <- &z
    [d { # => ['+', #x, #y] }, n { # => #z }]
"""
        for dest in [5,7]:
            self.build('shape-alias-'+str(dest), source(f"""Platform ~ => [[[['d' : 'e'], 'f'], ['d', ['e' : 'f']], ~, 'Z', 'D']]
Location [['d' : 'e'], 'f'] => ['R', 5]
Location ['d', ['e' : 'f']] => ['R', {dest}]
Location ~ => ['M', -24, 8]
Location 'Z' => ['R', 6]
Location 'D' => ['R', 9]
"""+logic))
            for _ in range(self.args.rounds):
                r,m=self.state()
                mem=bytearray(m)
                write(mem,BASE-24,8,r[6])
                self.verify(r,m,memory=mem,changed={9:r[5]+r[dest]},probes=[9],
                            accesses=[('write',BASE-24,8)])
        self.build('same-form-aliased', source("""
            Platform ~ => [['L', 'R', 'O']]
            Location 'L' => ['M', 0, 8]
            Location 'R' => ['M', 0, 8]
            Location 'O' => ['R', 5]
            Main [#x,#x,o] => o { # => 123 }
            Main _ => Fault ~
            Fault [_] => ~
        """))
        r,m=self.state()
        self.verify(r,m,changed={5:123},probes=[5],accesses=[])
        self.build('unobserved-site', source("""
            Platform ~ => [['A', 'B', 'C']]
            Location 'B' => ['R',6,'w']
            Location 'C' => ['R',5]
            Location 'A' => Fault ~
            Main [a,b,c] =>
                ignored <- Read a
                x <- Cell { &a Fault ~ }
                y <- Cell { &c 14 }
                [Select [x, y], b { # => 7 }]
            Select [&'A',z] => z
            Select [#f,z] => z { # => f }
            Read z => #z
            Fault [_] => ~
        """))
        self.verify(r,m,changed={5:14,6:7},accesses=[])
        self.build('read-zero',program("['R',0], "+R,"[a,b] => b { # => #a }"))
        self.verify(r,m,changed={5:0},probes=[5],accesses=[])
        self.build('keep-write-only',program("['M',0,8,'w']", "[x] => x { # => 7 }"))
        dest=bytearray(m)
        write(dest,BASE,8,7)
        self.verify(r,m,memory=dest,accesses=[('write',BASE,8)])
        print('PASS arbitrary sites, independent mappings, unobserved operations',self.count)

    def constraints(self):
        self.build('operation-specific',(ROOT/'examples/Access.vt').read_bytes())
        for _ in range(self.args.rounds):
            r,m=self.state()
            dest=bytearray(m)
            write(dest,BASE-8,8,r[5])
            self.verify(r,m,changed={6:read(m,BASE-8,4)},memory=dest,scratch={12},probes=[6],
                        accesses=[('read',BASE-8,4),('write',BASE-8,8)])
        self.build('forbidden-operation', source("""
            Platform ~ => [['a','b']]
            Access ['r','a'] => ['R',5]
            Access ['r','b'] => ['R',6]
            Main [a,b] => a { # => #b }
        """), 'E02')
        self.build('field-choice',source("""
            Platform ~ => [[['R',5],['R',6]]]
            Main [a,b] => a { # => ['?', ['M', Offset (#b), Width (#b)]] }
            Offset 0 => -8
            Offset _ => 8
            Width 1 => 4
            Width _ => 8
        """))
        for x in [0,1,2,MASK]:
            r,m=self.state()
            r[6]=x
            addr=BASE+8 if x else BASE-8
            w=4 if x==1 else 8
            self.verify(r,m,changed={5:read(m,addr,w)},accesses=[('read',addr,w)])
        self.build('conflict-in-one-arm',source("""
            Platform ~ => [[['R',5],['R',6]]]
            Main [#0,b] => [b { # => 1 }, b { # => 2 }]
            Main [a,b] => [a,b]
        """))
        for x in [0,1]:
            r,m=self.state()
            r[5]=x
            self.verify(r,m,status=2 if x==0 else 0,accesses=[])
        for reg in [10,17,28,29,30,31]:
            self.build(f'reserved-{reg}',program(R,'_ => ~',f'~, [{reg}]'),'E03')
        tests=[
            ('pair-constants','[a { # => 42 }, b { # => 16 }]',lambda r:{5:42,6:16}),
            ('two-sources',"a { # => ['+',#a,#b] }",lambda r:{5:r[5]+r[6]}),
            ('displaced',"[a { # => 5 }, b { # => #a }]",lambda r:{5:5,6:r[5]}),
            ('commuted',"a { # => ['+',-1,#a] }",lambda r:{5:r[5]-1}),
            ('large-and-small',"[a { # => 9223372036854775808 }, b { # => 1 }]",lambda r:{5:1<<63,6:1}),
        ]
        for name,expr,want in tests:
            self.build(name,program(f'{R}, {S}','[a,b] => '+expr,'~, ~'))
            for _ in range(self.args.rounds):
                r,m=self.state()
                self.verify(r,m,scratch=set(),changed=want(r),accesses=[])
        self.build('zero-store',program("['M',0,8]",'[x] => x { # => 0 }','~, ~'))
        r,m=self.state()
        mem=bytearray(m)
        write(mem,BASE,8,0)
        self.verify(r,m,memory=mem,scratch=set(),accesses=[('write',BASE,8)])
        # Sixteen separately demanded stores force a guard more than 4 KiB
        # from the failure exit. All three paths are verified, in particular
        # no stores execute after an invalid pointer or a disagreement.
        outputs=', '.join("Cell { ['D', #p, 8] #"+x+' }' for x in 'ab'*8)
        self.build('distant-failure',program(f"{R}, {S}, ['R',9]",'[a,b,p] => ['+outputs+']'))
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
            ('entry-structure',source("Platform ~ => 2\nMain _ => ~"),'E01'),
            ('bad-sites',source("Platform ~ => [1]\nMain _ => ~"),'E01'),
            ('bad-scratch',program(R,'[x] => x','[56], ~'),'E01'),
            ('bad-live',program(R,'[x] => x','~, [256]'),'E01'),
            ('missing-site',program("'X'",'[x] => x { # => 1 }'),'E02'),
            ('unmapped-read',program(R+", 'z'",'[x,z] => x { # => #z }'),'E02'),
            ('missing-arm',source("Platform ~ => [['b']]\nLocation 'a' => ['R',5]\nMain [b] => b { # => 1 }"),'E02'),
            ('forbidden-read',program(R+", ['M',0,8,'w']", '[x,b] => x { # => #b }'),'E03'),
            ('forbidden-read-reg',program(R+", ['R',6,'w']", '[x,b] => x { # => #b }'),'E03'),
            ('forbidden-move',program(R+", ['R',5,'r']", '[x,b] => b { # => #x }'),'E03'),
            ('restore-to-ro',program("['R',5,'r'], "+R, "[x,b] => [';', [b { # => 1 }], x]"),'E03'),
            ('bad-permission',program("['M',8,8,'z']", '[x] => x { # => 1 }'),'E03'),
            ('same-reg',program(R, '[x] => [x { # => 1 }, x { # => 2 }]'),'E04'),
            ('same-address',program("['R',9]", "[p] => [Cell { ['D', #p, 2] 13 }, Cell { ['D', #p, 1] 14 }]"),'E04'),
            ('no-free-cycle',program(R+', '+S,'[x,y] => [x { # => #y },y { # => #x }]','[7,7,8,5], [7]'),'E05'),
            ('no-free-copy',program("['M',0,8], ['M',8,8]",'[x,y] => y { # => #x }','[7], [7]'),'E05'),
            ('no-free-prior',program(R+', '+S,"[x,y] => [';', x { # => #y }, y { # => #x }]",'~, ~'),'E05'),
            ('exhausted',source("Platform ~ => [~]\nMain _ => Miss ~\nMiss [_] => ~"),'E08'),
        ]:
            self.build('reject-'+name,src,err)
        for num in [0,2,8,10,17,28,29,30,31,32,256,333]:
            self.build('reject-reg-'+str(num),program(f"['R',{num}]",'[x] => x { # => 1 }'),'E03')
        for i,site in enumerate(["['R', 5, 'r']", "['M',0,8,'r']", "['D',33554432,2,'r']"]):
            self.build('reject-ro-'+str(i), program(site, '[x] => x { # => 1 }'),'E03')
        for i,site in enumerate(["['M',-2049,1]", "['M',2048,1]", "['M',-1,2]", "['M',4,8]",
                                 "['M',0,3]", "['M',0,0]", "['M',0,273]", "['M',0,[8]]",
                                 "['D',33554431,1]", "['D',33558528,1]", "['D',33554433,4]"]):
            self.build('reject-offset-'+str(i),program(site,'[x] => x { # => 0 }'),'E06')
        for i,form in enumerate(['18446744073709551616','-9223372036854775809','[111]','[.,5]', '[. : 9]',
                                 '[-1]','~','['+','.join('*' for _ in range(65))+']','A']):
            self.build('reject-literal-'+str(i),
                       program(R,'[x] => x { # => '+form+' }\nF !A => ~'),'E07')
        # Each lane in the static case has a compatible control and a one-bit conflict.
        val=0xE281A3C4D5B6F178
        for w in [1,2,4,8]:
            for k in range(0,8,w):
                for reverse in [0,1]:
                    for mismatch in [0,1]:
                        right = (val >> (8*k)) ^ mismatch
                        tags = [f"Cell {{ ['M',-8,8] {val} }}", f"Cell {{ ['M',{k-8},{w}] {right} }}"]
                        if reverse: tags.reverse()
                        self.build(f'lane-{w}-{k}-{reverse}-{mismatch}',
                                   program('', '~ => ['+', '.join(tags)+']'), 'E04' if mismatch else None)
                        if not mismatch:
                            r,m=self.state()
                            expected=bytearray(m)
                            write(expected,BASE-8,8,val)
                            self.verify(r,m,memory=expected)
        print('PASS diagnostic, status 1 and zero output for',self.rejected,'invalid programs')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('guest',type=Path)
    ap.add_argument('compiler',type=Path)
    ap.add_argument('--seed',type=int)
    ap.add_argument('--rounds',type=int,default=16)
    ap.add_argument('--report',type=Path)
    a=ap.parse_args()
    if a.seed is None: a.seed=secrets.randbits(53)
    check(a.rounds>=4,'at least four rounds')
    print('seed',a.seed,'rounds',a.rounds)
    t=Tests(a)
    for f in [t.pointers,t.widths,t.preservation,t.allocation,t.literals,t.branches,t.sites,t.constraints,t.diagnostics]:
        f()
    print('PASS',len(t.items),'sources,',t.count,'state executions,',t.rejected,'compile-time rejections')
    if a.report:
        result=dict(compiler_sha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest(),
                    seed=a.seed, rounds=a.rounds, sources=len(t.items), executions=t.count,
                    rejections=t.rejected, cases=t.items)
        a.report.write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    main()

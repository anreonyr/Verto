"""Execute the bytes produced by the Verto program in a bounded RV64I interpreter."""
from pathlib import Path
import hashlib,random,struct,subprocess,sys,tempfile
root=Path(__file__).resolve().parents[1]
guest,compiler=map(lambda name:Path(name).resolve(),sys.argv[1:])
RW=33554432
def run(cmd,data):
    p=subprocess.run(cmd,input=data,capture_output=True,timeout=90)
    if p.returncode:raise RuntimeError((cmd,p.stderr[:350]))
    return p.stdout
def record(dst,d,src,s,k):
    if not -2048<=k<=2047:raise ValueError(k)
    return bytes([ord(dst),d,ord(src),s,(k>>8)&15,(k>>4)&15,k&15])
def pack(regs,mem):
    return struct.pack('<32Q',*regs)+mem
def check(actual,expect):
    if actual!=expect:raise ValueError((actual[:256].hex(),expect[:256].hex()))
with tempfile.TemporaryDirectory() as temp:
    path=Path(temp)
    generator=path/'Move.elf'
    execute=path/'raw'
    binary=path/'moves.bin'
    run(['gcc','-O2','-std=gnu11',root/'accept/Raw.c','-o',execute],b'')
    generator.write_bytes(run([guest,compiler],(root/'rules/Move.vt').read_bytes()))
    rng=random.Random(114514)
    def state():
        return [0]+[rng.getrandbits(64) for _ in range(31)],bytearray(rng.getrandbits(8) for _ in range(4096))
    def program(seq):
        code=run([guest,generator],b''.join(record(*r) for r in seq))
        if len(code)!=4*len(seq):raise ValueError('unexpected emitted length')
        binary.write_bytes(code)
        return code
    def simulate(initial):
        return run([execute,binary],initial)
    def transfer(d,b,t,i,j):
        return [('R',d,'M',b,i),('M',b,'R',d,j),('R',t,'R',d,0)]
    code=program(transfer(5,10,6,0,8))
    check(code,bytes.fromhex('83320500 23345500 13830200'))
    print('Move.elf sha256',hashlib.sha256(generator.read_bytes()).hexdigest())
    print('LD x5,0(x10) / SD x5,8(x10) / ADDI x6,x5,0:',code.hex())
    for n in range(148):
        if n<20:
            d,b,t,i,j=5,10,6,0,8
        else:
            d,b,t=rng.sample(range(1,32),3)
            i,j=[8*rng.randrange(-256,256) for _ in range(2)]
            if n==20: i,j=-2048,2040
            if n==21: i,j=0,0
            program(transfer(d,b,t,i,j))
        regs,mem=state()
        regs[b]=RW+2048
        if n==0:mem[2048:2056]=bytes.fromhex('efcdab8967452301')
        before=pack(regs,mem)
        value=mem[2048+i:2056+i]
        regs[d]=regs[t]=int.from_bytes(value,'little')
        mem[2048+j:2056+j]=value
        result=simulate(before)
        check(result,pack(regs,mem))
        if n==0:print('x10 =',hex(regs[b]),'x5 = x6 =',hex(regs[d]),'stored octets =',result[256+2056:256+2064].hex())
    print('PASS 20 initial states on the same code + 128 variable register/offset cases, all 32 registers and all 4096 bytes')
    # The first load makes the address consumed by the second load.
    program([('R',5,'M',10,0),('R',6,'M',5,8),('M',10,'R',6,16)])
    for n in range(32):
        regs,mem=state()
        regs[10]=RW+64
        pointer=8*rng.randrange(32,510)
        mem[64:72]=struct.pack('<Q',RW+pointer)
        before=pack(regs,mem)
        regs[5]=RW+pointer
        regs[6]=int.from_bytes(mem[pointer+8:pointer+16],'little')
        mem[80:88]=mem[pointer+8:pointer+16]
        check(simulate(before),pack(regs,mem))
    print('PASS 32 dependent address cases, first load supplies the second base')
    # Give a fixed schedule to Move, then compare with the stale-source error.
    # This is an experiment in dependency preservation, not register allocation.
    saved=program([('R',7,'R',5,0),('R',5,'R',6,0),('R',8,'M',7,0),('R',9,'M',5,0)])
    stale=program([('R',7,'R',5,0),('R',5,'R',6,0),('R',8,'M',5,0),('R',9,'M',5,0)])
    for n in range(32):
        regs,mem=state()
        a,b=rng.sample(range(512),2)
        regs[5]=RW+8*a
        regs[6]=RW+8*b
        old=int.from_bytes(mem[8*a:8*a+8],'little')
        new=int.from_bytes(mem[8*b:8*b+8],'little')
        if old==new:raise ValueError('indistinguishable words')
        before=pack(regs,mem)
        regs[7],regs[5]=regs[5],regs[6]
        regs[8],regs[9]=old,new
        binary.write_bytes(saved)
        check(simulate(before),pack(regs,mem))
        binary.write_bytes(stale)
        regs[8]=new
        check(simulate(before),pack(regs,mem))
    print('PASS 32 old and new address pairs. Reading both through the overwritten register loses the old value in 32/32 controls.')
    regs,mem=state()
    regs[10]=RW
    program([('R',0,'R',5,0),('M',10,'R',0,0)])
    before=pack(regs,mem)
    mem[:8]=bytes(8)
    check(simulate(before),pack(regs,mem))
    for k in [-8,1]:
        program([('R',5,'M',10,k)])
        p=subprocess.run([execute,binary],input=before,capture_output=True,timeout=10)
        if p.returncode!=125 or p.stdout or b'out-of-bounds or unaligned' not in p.stderr:raise ValueError(p)
    print('PASS x0 preservation, two runner rejection controls. No compiler integration implied.')

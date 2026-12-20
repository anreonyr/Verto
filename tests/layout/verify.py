"""Compare independent RV64I chains and observe actual physical Term placements."""
from hashlib import sha256
from pathlib import Path
from struct import unpack
import re
import subprocess
import sys

qemu = sys.argv[1]
base = Path('build')
tests = Path('tests/layout')
out = base/'layout'
out.mkdir(exist_ok=True)
sources = {'v0': Path('seed/v0.pat').read_bytes(),
           'linear': (base/'self.pat').read_bytes(),
           'banked': (base/'banked.pat').read_bytes()}
exe = {'v0': Path('seed/verto.elf'), 'linear': base/'qemu/B3.elf', 'banked': base/'banked/B3.elf'}
sample = (tests/'sample.pat').read_bytes()

def run(program, data, status=0, engine=qemu):
    result = subprocess.run([engine,program],input=data,capture_output=True,timeout=120)
    if result.returncode != status or (status and result.stdout):
        raise ValueError((program,status,result.returncode,len(result.stdout),result.stderr[:300]))
    if engine != qemu:
        print(program, result.stderr.decode().strip())
    return result.stdout

def build(name, compiler, data):
    result = run(compiler,data)
    if not result.startswith(b'\x7fELF'):
        raise ValueError('expected executable')
    path = out/(name+'.elf')
    path.write_bytes(result)
    path.chmod(0o755)
    return path

def fixture(label,name):
    src = sources[label]
    begin = src.index(b'build = Image(')
    end = src.index(b'startBuild = Mode(')
    return build(label+'-'+name,exe[label],src[:begin]+(tests/(name+'.pat')).read_bytes()+src[end:])

def check(condition,message):
    if not condition:
        raise ValueError(message)

for file in ['bridge.elf','B1.elf','B2.elf','B3.elf','B1.rv64i','B2.rv64i','B3.rv64i']:
    check((base/file).read_bytes()==(base/'qemu'/file).read_bytes(),file)
print('transition, B1, B2, B3 identical on both engines')
check(exe['linear'].read_bytes()!=exe['banked'].read_bytes(),'layout change had no effect')
for label,other in [('linear','banked'),('banked','linear')]:
    src = sources[label]
    check(not re.search(rb'\b(?:cat|Cat|Xcat|Single|CopyFirst|CopySecond)\s*\(',src),'old path present')
    check(len(re.findall(rb'^intrinsic = ',src,re.M))==26,'unexpected intrinsic count')
    check(run(exe[label],src,engine=base/'profile')==exe[label].read_bytes(),'runner mismatch')
    # The generator in the previous executable chooses the first output layout.
    cross = build(label+'-via-'+other,exe[other],src)
    check(cross.read_bytes()!=exe[label].read_bytes(),'expected a transition')
    check(run(cross,src)==exe[label].read_bytes(),'failed cross-build')
    print(other,'to',label,'converged after the transition')
    for old,new in [(b'cons(first, rest)',b'cat(first, rest)'),
                    (b'append(Onto(xs,c))',b'cat(xs,c)')]:
        check(src.count(old)==1,old)
        run(exe[label],src.replace(old,new),3)
    print(label,'frontend and backend rejected removed operation, empty stdout')
    probe = fixture(label,'probe')
    q,tag,*cells = unpack('<8Q',run(probe,sample))
    check(1<<26 <= q < (1<<26)+(1<<25)-16,'probe outside first half')
    addresses = []
    for index,value in enumerate((tag,17,29)):
        p = q+8*index
        actual = p if label=='linear' else p ^ (((p>>3)&1)<<25)
        slot = int(actual!=p)
        check(cells[2*index+slot]==value and cells[2*index+1-slot]==0,'physical placement')
        addresses.append(hex(actual))
    print(label,'append and attached fields verified, tag and field addresses',*addresses)

# Same input, three independently compiled consumers. Compare every tag, length,
# integer, field and text byte. Site differences are deliberately excluded.
tracers = {label:fixture(label,'image') for label in sources}
for label,src in [*sources.items(),('sample',sample)]:
    expected = run(tracers['v0'],src)
    check(len(expected)>100,'empty trace')
    for target in ('linear','banked'):
        check(run(tracers[target],src)==expected,('Image differs',label,target))
    print('Image identical',label,len(expected),sha256(expected).hexdigest())

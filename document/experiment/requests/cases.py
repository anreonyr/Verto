"""Run from the candidate checkout: python3 -B cases.py path/to/compiler.elf"""
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory

if not __debug__:
    raise RuntimeError('the checks require assertions')
compiler = Path(sys.argv[1]).resolve(strict=True)


def unpack(packet):
    """Check the wire bytes without importing any project or test helper."""
    assert packet[:1] == b'\1'
    packet = packet[1:]

    def take():
        nonlocal packet
        size, rest = packet.split(b':', 1)
        end = int(size)
        assert rest[end:end+1] == b','
        packet = rest[end+1:]
        return rest[:end]

    assert take() == b'test'
    files = {'Build.vt': take()}
    while packet:
        key = take().decode('ascii')
        assert key not in files, key
        files[key] = take()
    return files


with TemporaryDirectory() as tmp:
    base = Path(tmp)
    root = base/'input'
    receipt = base/'answer'
    binary = base/'program.elf'
    count = 0

    def write(key, body):
        out = root/key
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(body+'\n')

    def descriptor(name, folder, body, parts='', as_name=None):
        write('Project/'+name+'.vt',
              f'Provide () => ("{as_name or name}","{folder}",({parts}))\n'+body)

    def target(name='App', routes='()', extra=''):
        write('Build.vt',f'test () => ("{name}","Run",{routes})'+extra)

    def app(parts, imports=''):
        descriptor('App','Impl/App',f'Main () => (({parts}),"",({imports}),"Run")')

    def current():
        return run(['build/supply','--check',root,'test',receipt],
                   capture_output=True,timeout=10).returncode == 0

    def build(label, want, source=None):
        global count
        count += 1
        source = source or root
        proc = run(['build/supply',compiler,source,'test',receipt],
                   capture_output=True,timeout=60)
        if want is None:
            assert proc.returncode == 1 and not proc.stdout, (label,proc.stderr[-500:])
            return
        assert proc.returncode == 0, (label,proc.stderr[-650:])
        files = unpack(receipt.read_bytes())
        for k, v in files.items():
            if not k.startswith('@/'):
                assert (source/k).read_bytes() == v, (label,k)
        binary.write_bytes(proc.stdout)
        result = run(['build/run',binary],input=b'',capture_output=True,timeout=10)
        assert (result.returncode,result.stdout)==(0,want), (label,result.stdout,result.stderr[-220:])
        return files

    # The old flat spellings collide. Also leave a real marker and a valid
    # but different implementation where the old loader would descend.
    target('Compiler')
    direct = 'Main () => ((((),"Machine","ISA.vt")),"",(),"Run")'
    descriptor('Compiler','Impl/Code',direct,'("ISA","Machine","ISA.vt")')
    write('Impl/Code/Machine/ISA.vt','Run () => (65)')
    write('Impl/Code/Machine/Project.vt','not a declaration')
    write('Impl/Code/Machine/source/ISA.vt','Run () => (90)')
    write('Project/Broken.vt','not a declaration')
    first = build('folder',b'A')
    packet, code = receipt.read_bytes(), binary.read_bytes()
    assert set(first)=={'Build.vt','Project/Compiler.vt','Impl/Code/Machine/ISA.vt'}
    for child, value in [('Machine',66),('Local',67),('Public',68)]:
        descriptor('Compiler/'+child,'Impl/'+child,'Main () => (("ISA.vt"),"",(),"Run")')
        write('Impl/'+child+'/ISA.vt',f'Run () => ({value})')
    assert current()
    assert build('after adding children',b'A') == first
    assert (receipt.read_bytes(),binary.read_bytes())==(packet,code)
    for child, result in [('Machine',b'B'),('Local',b'C'),('Public',b'D')]:
        target('Compiler/'+child)
        files=build(child,result)
        assert 'Project/Compiler.vt' not in files
    print('PASS parent folder, marker decoy and three independent children',flush=True)

    # Borrowing must never call the selected provider's Main or follow
    # unused imports. An unrequested file may be absent.
    target()
    app('("Compiler","ISA")')
    hidden='Main () => Never (1)\nNever (0) => (("absent"),"",(),"Run")'
    descriptor('Compiler','Impl/Code',hidden,'("ISA","Machine","ISA.vt"),("Unused","","absent")')
    files=build('borrow without Main',b'A')
    assert set(files)=={'Build.vt','Project/App.vt','Project/Compiler.vt','Impl/Code/Machine/ISA.vt'}
    old_code=binary.read_bytes()
    assert current()
    write('Impl/Code/absent','not selected')
    assert current()
    descriptor('Compiler','Elsewhere/Logic',hidden,'("ISA","Backend","Encoding.vt")')
    write('Elsewhere/Logic/Backend/Encoding.vt','Run () => (65)')
    assert not current()
    write('Impl/Code/Machine/ISA.vt','Run () => (90)')
    moved=build('move + rename',b'A')
    assert binary.read_bytes()==old_code and moved['Project/App.vt']==files['Project/App.vt']
    assert 'Impl/Code/Machine/ISA.vt' not in moved and current()
    write('Elsewhere/Logic/Backend/Encoding.vt','Run () => (66)')
    assert not current()
    assert build('changed content',b'B')
    print('PASS borrowing, relocation, unused input and cache invalidation',flush=True)

    # Flattening the whole pair with # would conflate AB/C and A/BC.
    # An ordinary two-character filename must remain one filename.
    for provider, alias, value in [('A','BC',65),('AB','C',66)]:
        descriptor(provider,'Parts/'+provider,hidden,f'("{alias}","","Rule.vt")')
        write('Parts/'+provider+'/Rule.vt',f'{alias} () => {value}')
    write('Impl/App/XY','Run () => (BC (),C ())')
    for parts in ['("A","BC"),("AB","C")','("AB","C"),("A","BC")']:
        app(parts+',"XY"')
        files=build('same Form '+parts,b'AB')
        assert {'Parts/A/Rule.vt','Parts/AB/Rule.vt','Impl/App/XY'} <= files.keys()
    print('PASS identical leaf sequence, distinct field boundaries, both orders',flush=True)

    # One descriptor can be consumed by import and by fragment in either order.
    # Reusing the bytes must not reuse the private identity of the importer.
    descriptor('Tags','Impl/Tags','Main () => (("tag.vt"),"",(),"Value")',
               '("Tag","","tag.vt")')
    write('Impl/Tags/tag.vt','Value () => !Blue')
    compare='Run () => Test (A (),B ())\nTest (#v,#v) => (89)\nTest (_,_) => (78)'
    write('Impl/App/Main.vt',compare)
    app('"Main.vt"','("A","Value","A"),("B","Value","B")')
    left='("Left","Tags","Main",())'
    right='("Right","Tags","Main",())'
    def routes(new, settings):
        return f'(("App","App","Main",(("A","Left"),("B","{new}"))),{settings})'
    for role,settings,want in [('Left',left,b'Y'),('Right',left+','+right,b'N')]:
        target(routes=routes(role,settings))
        files=build('instance '+role,want)
        assert set(files)=={'Build.vt','Project/App.vt','Project/Tags.vt',
                            'Impl/App/Main.vt','Impl/Tags/tag.vt'}
    target(routes=routes('Left',left+','+left))
    build('duplicate route',None)
    target(routes=routes('Left',left+','+right))
    build('unused route',None)
    target()
    write('Impl/App/Main.vt',compare.replace('A ()','Value ()'))
    app('("Tags","Tag"),"Main.vt"','("Tags","Value","B")')
    assert len(build('borrow and import share physical read',b'N')) == 5
    print('PASS private identities, duplicate/unused routes and one physical read',flush=True)

    # Every negative has a valid counterpart. Supply decoys to ensure that a
    # missing export or mismatched identity cannot fall back to a file.
    app('("P","K")')
    write('Impl/P/k.vt','Run () => (65)')
    write('Impl/P/K','Run () => (90)')
    write('Impl/P/other.vt','Run () => (66)')
    good='("K","","k.vt")'
    descriptor('P','Impl/P',hidden,good)
    build('valid ordinary offer',b'A')
    for name,path,offers in [
        ('Q','Impl/P',good),('P','Impl/P',''),
        ('P','Impl/P',good+',("K","","other.vt")'),
        ('P','Impl/P','("K","","other.vt"),'+good),
        ('P','Impl//P',good),('P','Impl/P','("K","..","k.vt")'),
        ('P','Impl/P','("K","","a/b.vt")')]:
        descriptor('P',path,hidden,offers,as_name=name)
        build('invalid offer '+repr((name,path,offers)),None)
    target('P')
    ordinary='Main () => (("k.vt"),"",(),"Run")'
    descriptor('P','Impl/P',ordinary,as_name='Q')
    build('wrong root identity',None)
    descriptor('P','Impl/P',ordinary)
    build('right root identity',b'A')
    print('PASS missing, duplicate, malformed and mismatched offers',flush=True)

    # A generator only receives the requested input. A cold rebuild from
    # exactly this closed set must recreate its slot, not copy the answer.
    target(extra='\ncopy () => ("Copy","Main",())')
    descriptor('Copy','Tools/Copy','Main () => (("Copy.vt"),"",(),"Main")')
    write('Tools/Copy/Copy.vt','Main xs => xs')
    descriptor('P','Impl/P',hidden,'("Code","","k.vt"),("Never","","missing")')
    app('((),"copy","made.vt",(("P","Code")))')
    items=build('generated source',b'A')
    assert items['@/test/App/made.vt']==items['Impl/P/k.vt']
    before=(receipt.read_bytes(),binary.read_bytes())
    isolated=base/'closed'
    for k,v in items.items():
        if not k.startswith('@/'):
            p=isolated/k
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(v)
    root.rename(base/'unavailable')
    build('cold from requested inputs',b'A',isolated)
    assert before==(receipt.read_bytes(),binary.read_bytes())
    print('PASS generator and independent byte-identical cold rebuild',flush=True)
    print('PASS',count,'compiler invocations',flush=True)

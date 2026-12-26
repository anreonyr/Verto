"""Independent examples, only an explicit pair is published for Reverse."""
from view import Path, View, publish, build, run, snapshot, frame
from tempfile import TemporaryDirectory
import json,shutil,sys,subprocess

if not __debug__:raise RuntimeError('need assertions')
work=Path(sys.argv[1]).resolve()
tool=work/'publisher/pub.elf'
actual=Path(sys.argv[2]) if len(sys.argv)>2 else Path('source')
def fail(action):
    try:action()
    except (ValueError,FileNotFoundError):return
    raise AssertionError('unexpected success')

def write(k,s):
    p=root/k
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(s+'\n')

def check_packet(root,index,goal,packet):
    # Re-check only guest inputs. For a real cache also authenticate all
    # artifacts and tool identities (tool/build.sh). This test owns its packets.
    def get():
        nonlocal packet
        n,rest=packet.split(b':',1)
        n=int(n)
        assert rest[n:n+1]==b','
        packet=rest[n+1:]
        return rest[:n]
    assert packet[:1]==b'\1'
    packet=packet[1:]
    view=View(root,index)
    try:
        if get()!=goal.encode() or get()!=view.load('Build.vt'):return False
        while packet:
            key=get().decode('ascii')
            content=get()
            if not key.startswith('@/') and view.load(key)!=content:return False
    except (ValueError,OSError):return False
    return True

with TemporaryDirectory() as td:
    lab=Path(td)
    root=lab/'input'
    a,b='Examples/Reverse','Library/Sequence'
    # No other project, test tree, original Build script or complete checkout.
    for key in [a+'/Project.vt',a+'/source/Main.vt',b+'/Project.vt',b+'/source/Operations.vt']:
        p=root/key;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(actual/key,p)
    write('Build.vt','reverse () => ("Reverse","Run",())')
    pub=publish(root,[a,b],tool,lab/'one')
    vu,info=build(root,lab/'one','reverse',lab/'first')
    assert list(vu.keys)==['Reverse/Project.vt','Sequence/Project.vt','Sequence/Operations.vt','Reverse/Main.vt']
    first=(lab/'first.src').read_bytes()
    expected=(lab/'first.elf').read_bytes()
    assert expected==(work/'latest/reverse.elf').read_bytes()
    assert run(lab/'first.elf',b'example',[])==b'elpmaxe'
    assert check_packet(root,lab/'one','reverse',first)
    print('PASS isolated pair',pub,'build',info['total_steps'],'steps')
    old=(root/b)
    new='Archive/Strings'
    (root/new).parent.mkdir()
    old.rename(root/new)
    assert not check_packet(root,lab/'one','reverse',first)
    # Put a different valid implementation at the old address.
    old.mkdir(parents=True)
    shutil.copyfile(root/new/'Project.vt',old/'Project.vt')
    write(b+'/source/Operations.vt','Cat x => x\nRev x => x\nTurn x => x\nHas x => x\nCompare x => x')
    for n,paths in enumerate(([b,new],[new,b])):
        fail(lambda:publish(root,paths,tool,lab/('collision'+str(n))))
        assert not (lab/('collision'+str(n))).exists()
    publish(root,[new,a],tool,lab/'two')
    assert check_packet(root,lab/'two','reverse',first)
    moved,_=build(root,lab/'two','reverse',lab/'moved')
    assert (lab/'moved.elf').read_bytes()==expected and (lab/'moved.src').read_bytes()==first
    assert all(not x.startswith(b+'/') for x in moved.reads)
    p=root/new/'source/Operations.vt'
    p.write_bytes(p.read_bytes()+b'\n// edit\n')
    assert not check_packet(root,lab/'two','reverse',first)
    print('PASS relocation, decoy, both duplicate orders, unchanged packet and code, changed input detected')
    snapshot(moved,lab/'standalone')
    shutil.rmtree(root)
    shutil.rmtree(lab/'two')
    # The compiler and unmodified C transport rebuild without an index or publisher.
    data=subprocess.check_output(['build/supply','tool/seed.elf',lab/'standalone','reverse',lab/'rebuilt.src'],stderr=subprocess.DEVNULL)
    assert data==expected and (lab/'rebuilt.src').read_bytes()==first
    print('PASS independent cold rebuild after removing the original source and publication')
    write('Build.vt','test () => ("App","Run",( ("App","App","Main",(("A","Left"),("B","Right"))),("Left","Sequence","Main",()),("Right","Sequence","Main",())))')
    write('Root/Project.vt','Provide () => ("App",())\nMain () => (("Main.vt"),"",(("A","Value","A"),("B","Value","B")),"Run")')
    write('Root/source/Main.vt','Run () => Test (A (),B ())\nTest (#v,#v) => (89)\nTest (_,_) => (78)')
    write('Lib/Project.vt','Provide () => ("Sequence",())\nMain () => (("Main.vt"),"",(),"Value")')
    write('Lib/source/Main.vt','Value () => !Blue')
    publish(root,['Root','Lib'],tool,lab/'tags')
    v,_=build(root,lab/'tags','test',lab/'tags-different')
    assert len(v.keys)==4 and run(lab/'tags-different.elf',b'',[])==b'N'
    write('Build.vt','test () => ("App","Run",( ("App","App","Main",(("A","Left"),("B","Left"))),("Left","Sequence","Main",())))')
    v,_=build(root,lab/'tags','test',lab/'tags-equal')
    assert len(v.keys)==4 and run(lab/'tags-equal.elf',b'',[])==b'Y'
    print('PASS two instances of one provider keep distinct private names, two ports to one instance agree')
    for i,body in enumerate(['("X",(("K","","a"),("K","","b")))','("..",())','("Kit/Public",())','("X",(("A","../No","hidden")))','("X",(("A","","../file")))','("X",(("A","Lib","a/b")))','("X",(("K","A","..")))','("X",(("K","A",".")))','("X",(("K","A","a b")))','("Kit/Local/Child",())','("",())']):
        write('Bad/Project.vt','Provide () => '+body)
        fail(lambda:publish(root,['Bad'],tool,lab/('bad'+str(i))))
    print('PASS duplicate fragment and invalid provider, directory and file names')
    write('Build.vt','test () => ("App","Run",())')
    write('Root/Project.vt','Provide () => ("App",())\nMain () => ((((),"/Compiler/Public","ISA")),"",(),"Run")')
    desc='Provide () => ("Compiler",(("ISA","Machine","ISA.vt")))\nMain () => (("DoesNotExist.vt"),"",(("Uninstalled","Never")),"Run")'
    write('Other/Project.vt',desc)
    write('Other/source/Machine/ISA.vt','Run () => (65)')
    write('Other/source/Public/Secret','Run () => (66)')
    write('Broken/Project.vt','broken')
    publish(root,['Root','Other'],tool,lab/'fragment')
    v,_=build(root,lab/'fragment','test',lab/'frag1')
    assert run(lab/'frag1.elf',b'',[])==b'A'
    assert list(v.keys)==['App/Project.vt','Compiler/Public/ISA']
    assert 'Broken/Project.vt' not in v.reads
    fail(lambda:v.load('Compiler/Public/Secret'))
    fail(lambda:v.load('Compiler/Ghost/Project.vt'))
    write('Other/Project.vt',desc.replace('"Machine","ISA.vt"','"Backend","Encoding.vt"'))
    write('Other/source/Backend/Encoding.vt','Run () => (65)')
    write('Other/source/Machine/ISA.vt','Run () => (66)')
    fail(lambda:View(root,lab/'fragment').load('Compiler/Public/ISA'))
    publish(root,['Other','Root'],tool,lab/'fragment2')
    v,_=build(root,lab/'fragment2','test',lab/'frag2')
    assert (lab/'frag1.src').read_bytes()==(lab/'frag2.src').read_bytes()
    assert (lab/'frag1.elf').read_bytes()==(lab/'frag2.elf').read_bytes()
    assert 'Other/source/Machine/ISA.vt' not in v.reads
    print('PASS fragment move and rename with decoy, stale binding rejected, no supplier Main or unrelated file read')
    write('Parent/Project.vt','Provide () => ("Compiler",(("ISA","Machine","ISA.vt")))')
    write('Parent/source/Machine/ISA.vt','old')
    write('Child/Project.vt','Provide () => ("Compiler/Machine",())')
    write('Child/source/ISA.vt','new')
    write('Solo/Project.vt','Provide () => ("Public",(("OK","Good","ok.vt")))\nMain () => Spin ()\nSpin () => Spin ()')
    write('Solo/source/Good/ok.vt','yes')
    write('Solo/source/Main.vt','self')
    publish(root,['Parent'],tool,lab/'parent')
    publish(root,['Child','Solo','Parent'],tool,lab/'nested')
    p=View(root,lab/'parent')
    q=View(root,lab/'nested')
    for key in ['Compiler/Public/ISA','Compiler/Local/Machine/ISA.vt']:
        assert p.load(key)==q.load(key)==b'old\n'
    assert q.load('Compiler/Machine/ISA.vt')==b'new\n'
    assert q.load('Public/Main.vt')==b'self\n' and q.load('Public/Public/OK')==b'yes\n'
    fail(lambda:p.load('Compiler/Machine/ISA.vt'))
    print('PASS internal subfolder and same-spelled child stay distinct, top-level Public and unevaluated Main')

"""Drive real compiler turns against isolated source trees, including failures."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from transcript import inputs

assert __debug__
runner = Path('build/run')
compiler = Path('tool/seed.elf')

def execute(image, data=b''):
    return run([runner, image], input=data, capture_output=True, check=True, timeout=30).stdout

reverse = Path('build/reverse.src')
assert list(inputs(reverse)) == ['Reverse/Project.vt', 'Sequence/Project.vt',
                                 'Sequence/Operations.vt', 'Reverse/Main.vt']
assert execute('build/reverse.elf', b'abcd') == b'dcba'
assert execute(compiler, reverse.read_bytes()) == b'\0' + Path('build/reverse.elf').read_bytes()
for name, selected, omitted in [('map','Report','Compile'), ('mixed','Compile','Report')]:
    files = inputs(f'build/{name}.src')
    assert f'Layout/{selected}.vt' in files and f'Layout/{omitted}.vt' not in files
assert 'Machine/Project.vt' not in inputs('build/audit.src')
print('PASS isolated discovery, selected fragments and direct transcript replay')

with TemporaryDirectory() as d:
    root = Path(d)
    def write(path, body):
        p = root / path
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(body if isinstance(body, bytes) else (body + '\n').encode())

    def build(settings='()', expect=b'Y', extra=''):
        write('Build.vt', f'test () => ("App","Run",{settings})\n' + extra)
        receipt = root / 'request'
        proc = run(['build/supply', compiler, root, 'test', receipt],
                   capture_output=True, timeout=30)
        if expect is None:
            assert proc.returncode == 1 and not proc.stdout, (settings, proc.stderr[-300:])
            return
        assert proc.returncode == 0, (settings, proc.stderr[-600:])
        image = root / 'product'
        image.write_bytes(proc.stdout)
        assert execute(image) == expect
        return inputs(receipt)

    write('Broken/Project.vt', 'invalid !!!')
    write('App/Project.vt', 'Main () => (("Main.vt"),"",(("A","Value","A"),("B","Value","B")),"Run")')
    write('App/Main.vt', 'Run () => Test A(()) B(())\nTest #v #v => (89)\nTest _ _ => (78)')
    write('Lib/Project.vt', 'Main () => (("Main.vt"),"",(),"Value")')
    write('Lib/Main.vt', 'Value () => `Blue')
    left = '("Left","Lib","Main",())'
    right = '("Right","Lib","Main",())'
    def binding(ports, owners=left):
        return f'(("App","App","Main",({ports})),{owners})'
    same = '("A","Left"),("B","Left")'
    assert len(build(binding(same))) == 4
    assert len(build(binding('("A","Left"),("B","Right")', left+','+right), b'N')) == 4
    build(binding(same, left+','+right), None)
    build(binding(same, left+','+left), None)
    build(binding(same+',("A","Left")'), None)
    build(binding(same+',("C","Left")'), None)
    build(expect=None)
    print('PASS shared and distinct instances, one physical read, missing and ambiguous bindings')

    write('App/Project.vt', 'Main () => (("Main.vt"),"",(("Peer","Step")),"Run")')
    write('App/Main.vt', 'Run () => Step (1)\nRun (1) => (89)')
    write('Peer/Project.vt', 'Main () => (("Main.vt"),"",(("App","Run")),"Step")')
    write('Peer/Main.vt', 'Step xs => Run xs')
    build()
    print('PASS a cycle with actual declarations')

    copy = 'copy () => ("Copy","Main",())'
    write('Copy/Project.vt', 'Main () => (("Main.vt"),"",(),"Main")')
    write('Copy/Main.vt', 'Main xs => xs')
    def program(parts):
        write('App/Project.vt', f'Main () => (({parts}),"",(),"Run")')
    body = b'Run () => (89)\n// \0\xff\n'
    write('App/first', body[:7])
    write('App/last', body[7:])
    inner = '((),"copy","Inside.vt",("first","last"))'
    outer = f'((),"copy","Outside.vt",({inner}))'
    program(outer)
    files = build(extra=copy)
    assert list(files)[-2:] == ['test/App/Inside.vt','test/App/Outside.vt']
    assert files['test/App/Inside.vt'] == files['test/App/Outside.vt'] == body
    program(inner+','+inner)
    build(extra=copy, expect=None)
    program('((),"test","Cycle.vt",())')
    build(expect=None)
    program(inner)
    write('Copy/Main.vt', 'Main () => ()')
    build(extra=copy, expect=None)
    for bad in ['"../Lib/Main.vt"', '".."', '"Missing.vt"', '"Link.vt"']:
        if bad == '"Link.vt"':
            (root / 'App/Link.vt').symlink_to('Main.vt')
        program(bad)
        build(expect=None)
    print('PASS nested binary arguments, duplicate outputs, cyclic and failing generators, invalid paths')

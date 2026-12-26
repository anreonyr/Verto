"""Drive real compiler turns against isolated source trees, including failures."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from transcript import inputs

from support import ROOT, BUILD, execute

assert __debug__
compiler = ROOT / 'tool/seed.elf'

with TemporaryDirectory() as d:
    root = Path(d)
    def write(path, body):
        p = root / path
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(body if isinstance(body, bytes) else (body + '\n').encode())

    def build(settings='()', expect=b'Y', extra=''):
        write('Build.vt', f'test () => ("App","Run",{settings})\n' + extra)
        receipt = root / 'request'
        proc = run([BUILD / 'supply', compiler, root, 'test', receipt], cwd=ROOT,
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
    write('App/source/Main.vt', 'Run () => Test (A (),B ())\nTest (#v,#v) => (89)\nTest (_,_) => (78)')
    write('Lib/Project.vt', 'Main () => (("Main.vt"),"",(),"Value")')
    write('Lib/Main.vt', 'Value () => !Blue')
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
    write('App/source/Main.vt', 'Run () => Step (1)\nRun (1) => (89)')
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
    write('App/source/first', body[:7])
    write('App/source/last', body[7:])
    inner = '((),"copy","Inside.vt",("first","last"))'
    outer = f'((),"copy","Outside.vt",({inner}))'
    program(outer)
    files = build(extra=copy)
    assert list(files)[-2:] == ['@/test/App/Inside.vt','@/test/App/Outside.vt']
    assert files['@/test/App/Inside.vt'] == files['@/test/App/Outside.vt'] == body
    # The cached packet contains binary generator outputs. Recheck the
    # generator and each argument through supply, never open @/ as a file.
    def current():
        return run([BUILD / 'supply', '--check', root, 'test', root / 'request'],
                   cwd=ROOT, capture_output=True, timeout=5).returncode == 0

    assert current()
    write('Copy/Main.vt', 'Main xs => ()')
    assert not current()
    write('Copy/Main.vt', 'Main xs => xs')
    assert current()
    write('App/source/last', body[7:] + b'x')
    assert not current()
    write('App/source/last', body[7:])
    assert current()
    program(inner+','+inner)
    build(extra=copy, expect=None)
    program('((),"test","Cycle.vt",())')
    build(expect=None)
    program(inner)
    write('Copy/Main.vt', 'Main () => ()')
    build(extra=copy, expect=None)
    # A missing source file may not fall back to another file beside Project.vt.
    write('App/Missing.vt', 'Run () => (89)')
    for bad in ['"../Lib/Main.vt"', '".."', '"Missing.vt"', '"Link.vt"']:
        if bad == '"Link.vt"':
            (root / 'App/source/Link.vt').symlink_to('Main.vt')
        program(bad)
        build(expect=None)
    print('PASS nested binary arguments, duplicate outputs, cyclic and failing generators, invalid paths')

    # A directory inside an implementation carries only the files named by
    # the owner. All selected clauses compete in the same lexical scope.
    write('App/source/Rules/Body/First.vt', 'Pick _ => (89)')
    write('App/source/Rules/Body/Last.vt', 'Pick () => (78)')
    write('App/source/Rules/Body/Unused.vt', 'invalid')
    write('App/source/Main.vt', 'Run () => Pick ()')
    first = '((),"./Rules/Body","First.vt")'
    last = '((),"./Rules/Body","Last.vt")'
    program(f'{first},{last},"Main.vt"')
    assert set(build()) == {'App/Project.vt', 'App/Rules/Body/First.vt',
                            'App/Rules/Body/Last.vt', 'App/Main.vt'}
    assert current()
    write('App/source/Rules/Body/Unused.vt', 'still invalid')
    assert current()
    write('App/source/Rules/Body/First.vt', 'Pick _ => (88)')
    assert not current()
    program(f'{last},{first},"Main.vt"')
    build(expect=b'N')

    # A named group cannot fall back to the owner's own Main.vt. A bare
    # fragment still names a single file, never a slash-separated path.
    for bad in ['((),"./Rules/Body","Main.vt")', '"Rules/Body/First.vt"']:
        program(bad + ',"Main.vt"')
        build(expect=None)

    # The selected bytes belong to each importer. The same spelling in
    # the same file does not give two distinct instances the same tag.
    write('App/source/Rules/Tag.vt', 'Value () => !Blue')
    write('App/Project.vt', 'Main () => ((((),"./Rules","Tag.vt"),"Main.vt"),"",'
                            '(("Peer","Value","Other")),"Run")')
    write('Peer/Project.vt', 'Main () => ((((),"/App/Rules","Tag.vt")),"",(),"Value")')
    write('App/source/Main.vt', 'Run () => Test (Value (),Other ())\n'
                                'Test (#v,#v) => (89)\nTest (_,_) => (78)')
    assert list(build(expect=b'N')).count('App/Rules/Tag.vt') == 1
    assert current()
    marker = root / 'App/source/Rules/Project.vt'
    marker.symlink_to(root / 'App/Project.vt')
    assert not current()
    build(expect=None)
    marker.unlink()
    # A fragment directory has no descriptor of its own.
    build('(("App","App/Rules","Main",()))', expect=None)
    print('PASS ordered fragments, nested paths, cache and distinct importing scopes')

    # A two-character name is still one port. The qualified spelling
    # pairs two strings and can import a whole list or rename one rule.
    write('AB/Project.vt', 'Main () => (("Main.vt"),"",(),"Run")')
    write('AB/Main.vt', 'Run () => (65)')
    write('Libs/AB/Project.vt', 'Main () => (("Main.vt"),"",(),"Run Extra")')
    write('Libs/AB/Main.vt', 'Run () => (66)\nExtra () => (67)')
    write('App/Project.vt', 'Main () => ((),"",(("AB","Run")),"Run")')
    build(expect=b'A')
    write('App/Project.vt', 'Main () => ((),"",((("Libs","AB"),"Run Extra")),"Run")')
    assert 'Libs/AB/Project.vt' in build(expect=b'B')
    write('App/Project.vt', 'Main () => ((),"",((("Libs","AB"),"Extra","Run")),"Run")')
    assert not current()
    build(expect=b'C')
    # Redirecting a port discards its local default, without importing
    # the original provider. Malformed defaults are still rejected.
    redirect = '(("App","App","Main",(("AB","AB"))))'
    for group in ('Libs', 'Libs/..', 'Libs//Bad', 'Libs/9', '.'):
        write('App/Project.vt', f'Main () => ((),"",((("{group}","AB"),"Run")),"Run")')
        if group == 'Libs':
            assert 'Libs/AB/Project.vt' not in build(redirect, b'A')
        else:
            build(redirect, None)

    # Parent mounts follow their branch. A sibling reached by Leaf must
    # still use the physical location of Kit, without evaluating a global map.
    write('App/Project.vt', 'Main () => ((),"",((("Group","Kit"),"Run")),"Run")')
    write('Group/Kit/Project.vt', 'Main () => ((),"",(("./Leaf","Run")),"Run")')
    write('Group/Kit/source/Leaf/Project.vt', 'Main () => ((),"",(("Peer","Run")),"Run")')
    write('Group/Kit/source/Peer/Project.vt', 'Main () => (("Main.vt"),"",(),"Run")')
    write('Group/Kit/source/Peer/Main.vt', 'Run () => (89)')
    assert 'Group/Kit/Peer/Main.vt' in build()

    # Two branches reach AB. Repeated paths agree or fail independent of
    # traversal order. An explicit binding decides both before comparison.
    write('Other/AB/Project.vt', 'Main () => (("Main.vt"),"",(),"Run")')
    write('Other/AB/Main.vt', 'Run () => (68)')
    write('Left/Project.vt', 'Main () => ((),"",((("Libs","AB"),"Run")),"Run")')
    write('App/source/Main.vt', 'Run () => (89)')
    for a, b in [('Left', 'Right'), ('Right', 'Left')]:
        write('App/Project.vt', f'Main () => (("Main.vt"),"",'
              f'(("{a}","Run","First"),("{b}","Run","Second")),"Run")')
        write('Right/Project.vt', 'Main () => ((),"",((("Libs","AB"),"Run")),"Run")')
        assert 'Libs/AB/Project.vt' in build()
        write('Right/Project.vt', 'Main () => ((),"",((("Other","AB"),"Run")),"Run")')
        build(expect=None)
        files = build('(("AB","Other/AB","Main",()))')
        assert 'Other/AB/Main.vt' in files and 'Libs/AB/Project.vt' not in files
    print('PASS local defaults, two-letter ports, rebind, inherited mounts and diamonds')

    # Entering a nested instance by its full address has to locate its
    # siblings exactly as descending through its parent would. The root
    # copy is deliberately valid and returns a different byte.
    write('G/Kit/Project.vt', 'Main () => ((),"",(("./Leaf","Run")),"Run")')
    write('G/Kit/source/Leaf/Project.vt', 'Main () => ((),"",(("Peer","Run")),"Run")')
    write('G/Kit/source/Peer/Project.vt', 'Main () => (("Main.vt"),"",(),"Run")')
    write('G/Kit/source/Peer/Main.vt', 'Run () => (89)')
    write('Kit/Project.vt', 'unused')
    write('Kit/source/Peer/Project.vt', 'Main () => (("Main.vt"),"",(),"Run")')
    write('Kit/source/Peer/Main.vt', 'Run () => (78)')
    write('App/source/Main.vt', 'Run () => First ()')
    for a, b in [('Kit', 'Kit/Leaf'), ('Kit/Leaf', 'Kit')]:
        write('App/Project.vt', f'Main () => (("Main.vt"),"",'
              f'((("G","{a}"),"Run","First"),(("G","{b}"),"Run","Second")),"Run")')
        files = build()
        assert 'G/Kit/Peer/Main.vt' in files and 'Kit/Peer/Project.vt' not in files
    print('PASS one-letter prefix and consistent nested peers for both orders')

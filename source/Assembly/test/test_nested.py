"""Resolve the same logical instance tree through different physical mounts."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from support import BUILD, ROOT, execute
from transcript import inputs


with TemporaryDirectory() as tmp:
    root = Path(tmp)

    def put(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + '\n')

    def project(key, descriptor, body=None):
        directory = root / key.replace('/', '/source/')
        put(directory / 'Project.vt', 'Main () => ' + descriptor)
        if body is not None:
            put(directory / 'source/Main.vt', body)
        return directory

    def build(owner, expected, settings='()', extra=''):
        put(root / 'Build.vt', f'test () => ("{owner}","Run",{settings})\n' + extra)
        request = root / 'input'
        proc = run([BUILD / 'supply', ROOT / 'tool/seed.elf', root, 'test', request],
                   cwd=ROOT, capture_output=True, timeout=40)
        if expected is None:
            assert proc.returncode == 1 and not proc.stdout, (owner, settings, proc.stderr[-300:])
            return
        assert not proc.returncode, (owner, settings, proc.stderr[-500:])
        image = root / 'app.elf'
        image.write_bytes(proc.stdout)
        result = execute(image)
        assert result == expected, (owner, settings, result, expected)
        return inputs(request)

    # Sibling, root and child imports. A top-level Peer must never be a fallback.
    plain = '(("Main.vt"),"",(),"Run")'
    lib = project('Kit', '((),"",(("./Leaf","Run")),"Run")')
    leaf = project('Kit/Leaf',
                   '(("Main.vt"),"",(("Peer","Run","P"),("/Shared","Run","S"),'
                   '("./Item","Run","I")),"Run")',
                   'Run () => (P(()),S(()),I(()))')
    peer = project('Kit/Peer', plain, 'Run () => 65')
    project('Kit/Leaf/Item', plain, 'Run () => 67')
    project('Shared', plain, 'Run () => 66')
    project('Peer', plain, 'Run () => 90')
    files = build('Kit', b'ABC')
    assert 'Kit/Peer/Project.vt' in files and 'Peer/Project.vt' not in files
    assert 'Kit/Leaf/Item/Main.vt' in files
    assert 'Kit/Project.vt' not in build('Kit/Leaf', b'ABC')
    build('Kit/Leaf', b'ZBC', '(("Kit/Leaf","Kit/Leaf","Main",(("Peer","Peer"))))')
    (peer / 'Project.vt').unlink()
    build('Kit', None)
    put(peer / 'Project.vt', 'Main () => ' + plain)
    print('PASS nested root, peer, child and explicit port override, no fallback')

    # Both mounts inherit the same source tree. The grandchild defines a
    # private tag. Only an explicit edge to the same instance makes it equal.
    project('Kit/Leaf/Item', plain, 'Run () => `Private')
    project('App', '(("Main.vt"),"",(("Left","Run","A"),("Right","Run","B")),"Run")',
            'Run () => Check A(()) B(())\nCheck #v #v => (89)\nCheck _ _ => (78)')
    left = '("Left","Kit","Main",())'
    right = '("Right","Kit","Main",())'
    distinct = build('App', b'N', f'({left},{right})')
    assert set(distinct) == set(files) | {'App/Project.vt', 'App/Main.vt'}
    share = '("Right","Kit","Main",(("./Leaf","Left/Leaf")))'
    build('App', b'Y', f'({left},{share})')
    # An exact binding overrides the physical prefix, only on the right.
    other = project('Other', plain, 'Run () => 67')
    put(other / 'Project.vt', 'Pick () => ' + plain)
    override = '("Right/Leaf/Item","Other","Pick",())'
    changed = build('App', b'N', f'({left},{right},{override})')
    assert {'Other/Main.vt','Kit/Leaf/Item/Main.vt'} <= set(changed)
    build('App', None, f'({left},{share},{override})')
    print('PASS inherited mounts, distinct grandchild keys, explicit sharing and local override')

    # A child can call back via a port. Visibility is still decided by exports.
    project('Graph', '(("Main.vt"),"",(("./Node","Step")),"Run")',
            'Run () => Step (1)\nRun (1) => (89)\nPrivate xs => Run xs')
    node = project('Graph/Node', '(("Main.vt"),"",(("Parent","Run")),"Step")',
                   'Step xs => Run xs')
    cycle = '(("Box","Graph","Main",()),("Box/Node","Graph/Node","Main",(("Parent","Box"))))'
    build('Box', b'Y', cycle)
    put(node / 'Project.vt', 'Main () => (("Main.vt"),"",(("Parent","Private","Run")),"Step")')
    build('Box', None, cycle)
    print('PASS nested recursion and private exports across parent and child')

    # Only a real project can be an intermediate node. Check canonical keys
    # and reject links without asking the host to search for alternatives.
    marker = lib / 'Project.vt'
    marker.unlink()
    build('Kit/Leaf', None)
    marker.symlink_to(leaf / 'Project.vt')
    build('Kit/Leaf', None)
    other = project('Other', plain, 'Run () => 65')
    (root / 'Alias').symlink_to(other)
    build('Alias', None)
    for bad in ('/Shared', 'Shared/', 'Kit//Leaf', '.', '..', '../Peer', 'Kit/./Leaf', 'Kit/../Peer'):
        build(bad, None)
    print('PASS required ancestor markers, links and noncanonical paths')

    # The raw file has precisely the old target/owner/slot spelling.
    project('test', 'bad')
    raw = project('test/App', 'bad')
    put(raw / 'source/Body.vt', 'Run () => (89)')
    project('Tools', 'bad')
    project('Tools/Copy', '(("Main.vt"),"",(),"Main")', 'Main xs => xs')
    project('App', '((((),"copy","Body.vt",(((),"/test/App","Body.vt")))),"",(),"Run")')
    files = build('App', b'Y', extra='copy () => ("Tools/Copy","Main",())')
    assert files['@/test/App/Body.vt'] == files['test/App/Body.vt']
    assert 'Tools/Project.vt' not in files and 'test/App/Project.vt' not in files
    print('PASS independent nested generator, source and generated keys stay distinct')

    # A repeated mount shares physical inputs but never a generated slot
    # across distinct instances. The two produced modules own distinct tags.
    project('Pair', '(("Main.vt"),"",(("Left","Run","A"),("Right","Run","B")),"Run")',
            'Run () => Check A(()) B(())\nCheck #v #v => (89)\nCheck _ _ => (78)')
    project('Pack', '((),"",(("./Part","Run")),"Run")')
    part = project('Pack/Part', '((((),"copy","Body.vt",("input"))),"",(),"Run")')
    put(part / 'source/input', 'Run () => `Token')
    mounts = '(("Left","Pack","Main",()),("Right","Pack","Main",()))'
    files = build('Pair', b'N', mounts, 'copy () => ("Tools/Copy","Main",())')
    assert {k for k in files if k.startswith('@/')} == {
        '@/test/Left/Part/Body.vt', '@/test/Right/Part/Body.vt'}
    print('PASS generated fragments are owned by the full instance address')

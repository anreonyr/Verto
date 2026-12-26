"""One project identity, different physical addresses, no search by basename."""
from pathlib import Path
from shutil import copy
from subprocess import run
import sys
from tempfile import TemporaryDirectory

from support import BUILD, ROOT, execute
from transcript import inputs


with TemporaryDirectory() as tmp:
    root = Path(tmp)
    tree = root / 'source'
    (root / 'test').mkdir()
    for name in ('run.py', 'support.py'):
        copy(ROOT / 'test' / name, root / 'test')

    def write(path, text):
        file = tree / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text + '\n')

    def listed(scope, *expected):
        p = run([sys.executable, '-B', 'test/run.py', '--list', scope], cwd=root,
                capture_output=True, text=True, timeout=15)
        assert p.returncode == (0 if expected else 2), (scope, p.stderr)
        assert p.stdout.splitlines() == list(expected), (scope, p.stdout)

    def compile_at(folder, reject=False, *, declaration=None):
        declaration = declaration or f'("App","Run",(("App","{folder}","Main",())))'
        write('Build.vt', 'echo () => ' + declaration)
        p = run([BUILD / 'supply', ROOT / 'tool/seed.elf', tree, 'echo', root / 'record'],
                cwd=ROOT, capture_output=True, timeout=45)
        assert p.returncode == int(reject), (folder, p.stderr[-500:])
        if reject:
            assert not p.stdout
        else:
            (root / 'image').write_bytes(p.stdout)
            assert execute(root / 'image', b'abc') == b'abc'
            return p.stdout, inputs(root / 'record')

    def current():
        return run([BUILD / 'supply', '--check', tree, 'echo', root / 'saved'],
                   cwd=ROOT, capture_output=True).returncode == 0

    write('App/Project.vt', 'Main () => ((),"",(("./Inner","Echo","Run")),"Run")')
    write('App/test/test_outer.py', '')
    write('App/source/Inner/Project.vt', 'Main () => (("Main.vt"),"",(),"Echo")')
    write('App/source/Inner/source/Main.vt', 'Echo xs => xs')
    write('App/source/Inner/test/test_inner.py', '')
    original, keys = compile_at('App')
    copy(root / 'record', root / 'saved')
    assert current()

    folder = 'Examples/Streams/App'
    (tree / folder).parent.mkdir(parents=True)
    (tree / 'App').rename(tree / folder)
    assert not current()
    write('Examples/test/test_fake.py', 'raise AssertionError')
    write('Elsewhere/App/Project.vt', 'unrelated')
    write('Elsewhere/App/test/test_other.py', '')
    outer = f'source/{folder}/test/test_outer.py'
    inner = f'source/{folder}/source/Inner/test/test_inner.py'
    for scope in ('Examples', folder, 'source/Examples/Streams', 'source/' + folder):
        listed(scope, outer, inner)
    listed(folder + '/Inner', inner)
    listed(inner, inner)
    listed('Elsewhere/App', 'source/Elsewhere/App/test/test_other.py')
    listed('App')
    listed('Examples/test')
    compile_at('App', reject=True)
    compile_at('Examples', reject=True)
    # A valid fragment in a plain folder still has no supplying project.
    write('Examples/Loose.vt', 'Run xs => xs')
    write('Consumer/Project.vt', 'Main () => ((((),"/Examples","Loose.vt")),"",(),"Run")')
    compile_at('Consumer', reject=True)
    # The same reference works as soon as Examples is a real flat project.
    write('Examples/Project.vt', 'Main () => ((),"",(),"")')
    compile_at('Consumer')
    (tree / 'Examples/Project.vt').unlink()

    direct, selected = compile_at(folder, declaration='(("Examples/Streams","App"),"Run",())')
    assert direct == original
    # An explicit replacement must not hide an ill-formed default.
    compile_at(folder, reject=True, declaration=(
        f'(("Examples/..","App"),"Run",(("App","{folder}","Main",())))'))
    moved, reads = compile_at(folder)
    assert reads == selected
    assert original == moved
    assert reads == {folder + k[len('App'):]: v for k, v in keys.items()}
    copy(root / 'record', root / 'saved')
    assert current()
    # A genuine owner inserts a source/ edge. A broken marker cannot turn
    # that edge into a directory group for either cache replay or tests.
    marker = tree / 'Examples/Project.vt'
    marker.write_text('unrelated')
    assert not current()
    listed(folder)
    compile_at(folder, reject=True)
    marker.unlink()
    marker.symlink_to(tree / folder / 'Project.vt')
    assert not current()
    listed(folder)
    compile_at(folder, reject=True)
    marker.unlink()
    assert current()
    (tree / 'Alias').symlink_to(tree / 'Examples')
    listed('Alias/Streams/App')
    compile_at('Alias/Streams/App', reject=True)
    print('PASS explicit folders, inherited binding, namesakes, markers and cache replay')

"""An isolated tree proves the test runner does not depend on this repo's inventory."""
from pathlib import Path
from shutil import copy
from subprocess import run
import sys
from tempfile import TemporaryDirectory

from support import ROOT, BUILD


with TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / 'test').mkdir()
    for script in ('run.py', 'support.py', 'transcript.py'):
        copy(ROOT / 'test' / script, root / 'test')
    (root / 'tool').symlink_to(ROOT / 'tool')
    (root / 'build').mkdir()
    for binary in ('run', 'supply'):
        (root / 'build' / binary).symlink_to(BUILD / binary)

    def put(path, data):
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(data + '\n')

    put('source/Build.vt', 'echo () => ("Parent","Echo",())')
    parent = Path('source/Parent')
    put(parent / 'Project.vt', 'Main () => (("Main.vt"),"",'
                               '(("./Child","Echo","Call")),"Echo")')
    put(parent / 'source/Main.vt', 'Echo xs => Call xs')
    put(parent / 'test/test_first.py', "from support import target, execute\n"
                                      "assert execute(target('echo'), b'x') == b'x'")
    put(parent / 'test/examples/test_fake.py', 'raise AssertionError')
    put(parent / 'test/helper.py', 'raise AssertionError')
    child = parent / 'source/Child'
    put(child / 'Project.vt', 'Main () => (("Main.vt"),"",(),"Echo")')
    put(child / 'source/Main.vt', 'Echo xs => xs')
    put(child / 'test/test_second.py', "from support import target\nfrom transcript import inputs\n"
                                      "files = inputs(target('echo').with_suffix('.src'))\n"
                                      "assert 'Parent/Child/Main.vt' in files\n"
                                      "assert 'Sibling/Project.vt' not in files")
    put(parent / 'source/Orphan/source/Child/Project.vt', 'invalid')
    put(parent / 'source/Orphan/source/Child/test/test_fail.py', 'raise AssertionError')
    put(parent / 'source/Bad/test/test_fail.py', 'raise AssertionError')
    (root / parent / 'source/Bad/Project.vt').symlink_to(root / child / 'Project.vt')
    (root / parent / 'source/Link').symlink_to(root / child)
    put('source/Sibling/Project.vt', 'invalid')
    put('source/Sibling/test/test_fail.py', 'raise AssertionError')

    def invoke(scope, success=True):
        result = run([sys.executable, '-Bu', 'test/run.py', scope], cwd=root,
                     capture_output=True, text=True, timeout=30)
        assert (result.returncode == 0) == success, (result.stdout, result.stderr)
        return '\n'.join(row for row in result.stdout.splitlines()
                         if row.startswith(('TEST ', 'BUILD ')))

    both = invoke(parent)
    assert both.count('TEST ') == 2 and both.count('BUILD echo') == 1, both
    only = invoke(child)
    assert only.count('TEST ') == 1 and 'test_second.py' in only, only
    assert 'BUILD echo' in only  # a new invocation must not trust yesterday's ELF
    assert invoke('Parent/Child') == only
    assert invoke(parent / 'source') == only
    assert invoke('Parent') == both
    for invalid in ('Parent/Bad', 'Parent/Link', 'Parent//Child', 'Parent/../Sibling',
                    'Child', 'source/Parent/source/Orphan/source/Child',
                    'source/Parent/source/Bad/test/test_fail.py'):
        invoke(invalid, success=False)
    put(child / 'source/Main.vt', 'Echo xs => (89)')
    invoke(parent / 'test/test_first.py', success=False)
    invoke('Sibling', success=False)
    invoke('missing', success=False)
    print('PASS recursive ownership, fixture exclusion, fresh targets and failure propagation')

"""Use an isolated checkout. The runner must learn the test-to-target edges."""
import json
from pathlib import Path
from shutil import copy
from subprocess import run
import sys
from tempfile import TemporaryDirectory

from support import BUILD, ROOT


with TemporaryDirectory() as directory:
    root = Path(directory)
    tests = root / 'test'
    tests.mkdir()
    for script in ('run.py', 'impact.py', 'support.py'):
        copy(ROOT / 'test' / script, tests)
    copy(ROOT / 'Makefile', root)
    (root / 'tool').symlink_to(ROOT / 'tool')
    build = root / 'build'
    build.mkdir()
    for binary in ('run', 'supply'):
        (build / binary).symlink_to(BUILD / binary)
    (build / 'names').write_text('left right')
    for goal in ('core', 'left', 'right'):
        for suffix in ('.src', '.elf'):
            (build / (goal + suffix)).write_text(goal)
    for goal in ('left', 'right'):
        (tests / ('test_' + goal + '.py')).write_text(
            f"from support import target\nassert target('{goal}').is_file()\n")
    (tests / 'test_left.py').write_text(
        "from support import target\nfrom pathlib import Path\n"
        "assert target('left').is_file() and Path('fixture').read_bytes()\n")
    fixture = tests / 'fixture'
    fixture.write_text('old')

    def selected(fail=False):
        result = run([sys.executable, '-Bu', 'test/run.py', '--built', '--affected', '-j2'],
                     cwd=root, text=True, capture_output=True, timeout=30)
        assert bool(result.returncode) == fail, (result.stdout, result.stderr)
        return {Path(line.split()[1]).stem for line in result.stdout.splitlines()
                if line.startswith('TEST ')}

    assert selected() == {'test_left', 'test_right'}
    assert selected() == set()
    (build / 'left.src').write_text('new input, same ELF')
    assert selected() == {'test_left'}
    (build / 'right.elf').write_text('changed output')
    assert selected() == {'test_right'}
    fixture.write_text('new')
    assert selected() == {'test_left'}
    receipt = build / 'cache/checks/test/test_left.json'
    damaged = json.loads(receipt.read_text())
    del damaged['files']['test/fixture']
    receipt.write_text(json.dumps(damaged))
    assert selected() == {'test_left'}
    fixture.write_bytes(b'')
    assert selected(fail=True) == {'test_left'}
    fixture.write_text('new')
    assert selected() == {'test_left'}  # failure cannot publish or retain success
    (build / 'cache/checks/test/test_right.json').write_text('{')
    assert selected() == {'test_right'}
    (tests / 'test_left.py').write_text('pass\n')
    assert selected() == selected() == {'test_left'}  # no observed target
    print('PASS input, output, fixture, failure, damaged receipt and opaque test')

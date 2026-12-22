"""Select by project, directory or individual Python check. No suite inventory."""
import argparse
import os
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory

from support import ROOT, BUILD


def discover(base):
    # Only descend through the source tree. Fixtures may themselves contain
    # mock projects, including deliberately malformed ones.
    yield from sorted((base / 'test').glob('test_*.py'))
    children = base / 'source'
    if children.is_symlink():
        return
    for project in sorted(children.glob('*/Project.vt')):
        if project.is_file() and not project.parent.is_symlink():
            yield from discover(project.parent)


def select(scope):
    path = (ROOT / scope).resolve()
    if path == ROOT or ROOT in path.parents:
        if path.is_dir():
            if path.name == 'test':
                return sorted(path.glob('test_*.py'))
            if path.name == 'source':
                return [p for p in discover(path.parent) if path in p.parents]
            return list(discover(path))
        if path.is_file() and path.parent.name == 'test' and path.match('test_*.py'):
            return [path]
    # Short make targets, including the original public suite names.
    key = scope.lower()
    if key == 'smoke':
        return [p for p in discover(ROOT) if p.stem == 'test_smoke']
    if key == 'core':
        return select('Compiler') + select('Exact') + [ROOT / 'test/test_form.py']
    if key == 'native':
        return [ROOT / 'test/test_native.py', ROOT / 'test/test_notation.py']
    if key == 'project':
        return select('Assembly') + select('Reverse')
    project, _, check = key.partition('-')
    for child in sorted((ROOT / 'source').iterdir()):
        if child.name.lower() == project and child.is_dir():
            files = list(discover(child))
            if check:
                check = check.removeprefix('check_')
                files = [p for p in files if p.stem == 'test_' + check]
            return files
    return []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scope', nargs='?', default='.')
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--built', action='store_true', help='reuse this make invocation’s all target')
    args = parser.parse_args()
    if not __debug__ or os.environ.get('PYTHONOPTIMIZE'):
        parser.error('Assertions must be enabled')
    tests = select(args.scope)
    if not tests:
        parser.error('No tests found for ' + args.scope)
    if args.list:
        for f in tests:
            print(f.relative_to(ROOT))
        return
    with TemporaryDirectory(dir=BUILD, prefix='checks.') as tmp:
        # --built is used only after make all. Never infer freshness from an
        # existing ELF or accept stale stamps from an earlier test run.
        if args.built:
            for goal in ['core', *(BUILD / 'names').read_text().split()]:
                if not (BUILD / (goal + '.elf')).is_file():
                    raise FileNotFoundError(goal)
                (Path(tmp) / goal).touch()
        env = dict(os.environ, VERTO_TEST_SESSION=tmp, PYTHONDONTWRITEBYTECODE='1')
        env['PYTHONPATH'] = os.pathsep.join(filter(None, [str(ROOT / 'test'), env.get('PYTHONPATH')]))
        for f in tests:
            print('TEST', f.relative_to(ROOT), flush=True)
            result = run([sys.executable, '-Bu', f], cwd=f.parent, env=env)
            if result.returncode:
                sys.exit(f'FAIL {f.relative_to(ROOT)} (exit {result.returncode})')
    print('PASS', len(tests), 'Python checks for', args.scope)


if __name__ == '__main__':
    main()

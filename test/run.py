"""Select by project, directory or individual Python check. No suite inventory."""
import argparse
from concurrent.futures import as_completed, ThreadPoolExecutor
from time import monotonic
import os
import re
import stat
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory

from support import ROOT, BUILD


def descend(folder, name):
    """One physical address component, following tool/supply.c."""
    if not re.fullmatch(r'[A-Za-z_-][A-Za-z0-9_-]*', name) or name == '_':
        return None
    child = folder / name
    if folder.is_symlink() or child.is_symlink() or not child.is_dir():
        return None
    try:
        mode = (child / 'Project.vt').lstat().st_mode
    except FileNotFoundError:
        # A detached implementation or fixture is never a project group.
        if name not in ('source', 'test'):
            return child, False
    else:
        if stat.S_ISREG(mode):
            return child, True
    return None


def children(folder):
    if folder.is_dir() and not folder.is_symlink():
        for path in sorted(folder.iterdir()):
            node = descend(folder, path.name)
            if node is not None:
                yield node


def local(base):
    # Fixtures may be mock projects or even other test trees.
    folder = base / 'test'
    if folder.is_dir() and not folder.is_symlink():
        for f in sorted(folder.glob('test_*.py')):
            if f.is_file() and not f.is_symlink():
                yield f


def discover(base, owner=True):
    if owner:
        yield from local(base)
        base = base / 'source'
    for child, marked in children(base):
        yield from discover(child, marked)


def select(scope):
    if scope == '.':
        return list(discover(ROOT))
    parts = scope.split('/')
    # A checkout path spells out source/ at every real project. The folder
    # address omits those steps. Neither performs a search by instance name.
    checkout = parts[0] in ('source', 'test')
    base, owner = ROOT, True
    for i, name in enumerate(parts):
        if owner:
            if checkout and name == 'test':
                return [p for p in local(base) if not parts[i+1:] or parts[i+1:] == [p.name]]
            base = base / 'source'
            if checkout:
                if name != 'source':
                    return []
                owner = False
                continue
        node = descend(base, name)
        if node is None:
            break
        base, owner = node
    else:
        return list(discover(base, owner))
    if checkout:
        return []
    if len(parts) != 1:
        return []
    # Lowercase shortcuts never search for an unqualified descendant.
    key = scope.lower()
    if key == 'smoke':
        return [p for p in discover(ROOT) if p.stem == 'test_smoke']
    if key == 'rules':
        return select('Language/Evaluator') + [
            ROOT / 'test/test_grammar.py', ROOT / 'test/test_neighbours.py',
            ROOT / 'test/test_demand.py',
        ]
    if key == 'core':
        return select('Language/Compiler') + select('Library/Exact') + [
            ROOT / 'test/test_form.py', ROOT / 'test/test_space.py',
            ROOT / 'test/test_context.py', ROOT / 'test/test_selector.py',
        ]
    if key == 'native':
        return [ROOT / 'test/test_native.py', ROOT / 'test/test_notation.py', ROOT / 'test/test_runner.py']
    if key == 'project':
        return select('Language/Assembly') + select('Examples') + [
            ROOT / 'test/test_discovery.py', ROOT / 'test/test_folders.py',
        ]
    name, _, check = key.partition('-')
    matches = [node for node in children(ROOT / 'source') if node[0].name.lower() == name]
    if len(matches) != 1:
        return []
    files = list(discover(*matches[0]))
    if check:
        check = check.removeprefix('check_')
        files = [p for p in files if p.stem == 'test_' + check]
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scope', nargs='?', default='.')
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--built', action='store_true', help='reuse this make invocation’s all target')
    parser.add_argument('-j', type=int, default=1)
    parser.add_argument('--affected', action='store_true', help='reuse observed checks after make all')
    args = parser.parse_args()
    if args.j < 1 or (args.affected and not args.built):
        parser.error('Need positive concurrency and a current build for --affected')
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
        built = set()
        # --built is used only after make all. Never infer freshness from an
        # existing ELF or accept stale stamps from an earlier test run.
        if args.built:
            from impact import unchanged
            for goal in ['core', *(BUILD / 'names').read_text().split()]:
                if not (BUILD / (goal + '.elf')).is_file():
                    raise FileNotFoundError(goal)
                (Path(tmp) / goal).touch()
                built.add(goal)
        env = dict(os.environ, VERTO_TEST_SESSION=tmp, PYTHONDONTWRITEBYTECODE='1')
        env['PYTHONPATH'] = os.pathsep.join(filter(None, [str(ROOT / 'test'), env.get('PYTHONPATH')]))
        env['VERTO_POLICY'] = 'refresh' if args.built and not args.affected else 'reuse'

        def check(f):
            name = f.relative_to(ROOT)
            receipt = BUILD / 'cache/checks' / name.with_suffix('.json')
            if args.affected and unchanged(f, receipt, built):
                sys.stdout.write(f'UNCHANGED {name}\n')
                return 0
            command = [sys.executable, '-Bu', f]
            if args.built:
                receipt.parent.mkdir(parents=True, exist_ok=True)
                receipt.unlink(missing_ok=True)
                staged = Path(tmp) / name.with_suffix('.json')
                staged.parent.mkdir(parents=True, exist_ok=True)
                command = [sys.executable, '-Bu', ROOT / 'test/impact.py', f, staged]
            start = monotonic()
            # One write per event, even with unbuffered parallel workers.
            sys.stdout.write(f'TEST {name}\n')
            result = run(command, cwd=f.parent, env=env)
            if result.returncode:
                sys.exit(f'FAIL {name} (exit {result.returncode})')
            if args.built and staged.exists():
                staged.replace(receipt)
            sys.stdout.write(f'DONE {name} {monotonic()-start:.2f}s\n')
            return 1

        with ThreadPoolExecutor(max_workers=args.j) as pool:
            work = [pool.submit(check, test) for test in tests]
            try:
                count = sum(job.result() for job in as_completed(work))
            finally:
                for job in work:
                    job.cancel()
    print('PASS', count, 'Python checks for', args.scope, 'unchanged', len(tests)-count)


if __name__ == '__main__':
    main()

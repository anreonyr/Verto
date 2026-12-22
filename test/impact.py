"""Record successful checks' repo reads and calls to target(), never a test inventory."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys

from support import BUILD, ROOT, TARGETS


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def environment():
    # Scope host-dependent observations to this toolchain.
    import platform
    from importlib.metadata import PackageNotFoundError, version
    try:
        unicorn = version('unicorn')
    except PackageNotFoundError:
        unicorn = None
    return [platform.machine(), sys.version, unicorn, os.getenv('VERTO_ENV', ''),
            *[digest(ROOT / p) for p in ('Makefile', 'build/run', 'build/supply',
                                        'tool/seed.elf', 'tool/build.sh', 'tool/series.sh',
                                        'test/support.py', 'test/impact.py', 'test/run.py')]]


def evidence(paths, targets):
    files = {}
    for name in paths:
        path = ROOT / name
        if not path.is_relative_to(ROOT) or path.resolve() != path:
            raise ValueError('indirect input')
        files[name] = sorted(os.listdir(path)) if path.is_dir() else digest(path)
    images = {name: [digest(BUILD / (name + suffix)) for suffix in ('.src', '.elf')]
              for name in targets}
    return dict(files=files, images=images, host=environment())


def fingerprint(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()


def unchanged(test, receipt, built):
    try:
        previous = json.loads(receipt.read_bytes())
        if not isinstance(previous, dict) or previous.pop('digest', None) != fingerprint(previous):
            return False
        files, images = previous['files'], previous['images']
        # Tests with opaque subprocess inputs or test-only builds always run.
        return (isinstance(files, dict) and str(test.relative_to(ROOT)) in files
                and isinstance(images, dict) and bool(images) and images.keys() <= built
                and previous == evidence(files, images))
    except (OSError, KeyError, TypeError, ValueError, RuntimeError):
        return False


def observe(test, output):
    paths = {str(test.relative_to(ROOT))}
    active = True

    def read(event, args):
        if not active or event not in ('open', 'os.listdir', 'os.scandir'):
            return
        name = args[0]
        if not isinstance(name, (str, bytes)):
            return
        path = Path(os.path.abspath(os.fsdecode(name)))
        if path.is_relative_to(ROOT) and not path.is_relative_to(BUILD) and '__pycache__' not in path.parts:
            paths.add(str(path.relative_to(ROOT)))

    sys.addaudithook(read)
    sys.path.insert(0, str(test.parent))
    sys.argv = [str(test)]
    runpy.run_path(str(test), run_name='__main__')
    active = False
    if TARGETS:
        try:
            # A pre-existing .pyc can be read even with -B. Include its
            # source module when the importer did not open the .py itself.
            for module in tuple(sys.modules.values()):
                location = getattr(module, '__file__', None)
                if isinstance(location, str) and location.endswith('.py'):
                    read_path = Path(location).absolute()
                    if read_path.is_relative_to(ROOT):
                        paths.add(str(read_path.relative_to(ROOT)))
            record = evidence(sorted(paths), sorted(TARGETS))
            record['digest'] = fingerprint(record)
            output.write_text(json.dumps(record, sort_keys=True))
        except (OSError, ValueError, RuntimeError) as exc:
            print('Untracked inputs, always rerun', test, exc)


if __name__ == '__main__':
    observe(Path(sys.argv[1]), Path(sys.argv[2]))

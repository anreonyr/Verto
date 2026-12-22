"""Run an isolated snippet under the production compiler."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from support import BUILD, target


def execute(image, data):
    return run([BUILD / 'run', image], input=data, capture_output=True, timeout=30)


def compile_source(source, reject=False):
    # Empty first line declares no public symbols.
    result = execute(target('core'), ('\n' + source + '\n').encode())
    assert result.returncode == int(reject) and bool(result.stdout) != reject, (
        source, result.returncode, result.stdout[:60], result.stderr)
    return result.stdout


def check(source, data, expected):
    with TemporaryDirectory() as d:
        image = Path(d) / 'case.elf'
        image.write_bytes(compile_source(source))
        result = execute(image, data)
        assert (result.returncode, result.stdout) == (0, expected), (
            source, data, expected, result.returncode, result.stdout, result.stderr)

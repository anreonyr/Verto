"""Construct project packets and check their interpreted and compiled results."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from support import BUILD, target

COMPILER = target('core')
if not __debug__:
    raise RuntimeError('Run the tests with assertions enabled')


def net(data):
    if isinstance(data, str):
        data = data.encode()
    return str(len(data)).encode() + b':' + data + b','


def packet(source, files):
    return b'\0' + net(source) + b''.join(net(path) + net(body) for path, body in files)


def literal(value):
    if isinstance(value, str):
        return '"' + value + '"'
    if not value:
        return '~'
    return '(' + ','.join(map(literal, value)) + ')'


def module(name, exports, imports=(), *, atoms='', files=None):
    return name, files if files is not None else (name,), atoms, imports, exports


def project(*modules, entry=('App', 'Run')):
    return 'Main ~ => ' + literal((entry, modules)) + '\n'


def execute(image, data):
    return run([BUILD / 'run', image], input=data, capture_output=True, timeout=60)


def reject(label, data):
    for image in (COMPILER, target('interpret')):
        result = execute(image, data)
        assert result.returncode == 1 and not result.stdout, (
            label, image.name, result.returncode, len(result.stdout), result.stderr[-400:])


def check(label, source, files, expected, data=b''):
    request = packet(source, files)
    # All positive inputs expecting an empty argument return numeric
    # atoms. Compare their spellings against the native byte stream.
    if not data and expected is not None:
        interpreted = execute(target('interpret'), request)
        assert interpreted.returncode == 0 and interpreted.stdout == b''.join(
            str(x).encode() + b'\n' for x in expected), (label, interpreted)
    if expected is None:
        reject(label, request)
        return
    built = execute(COMPILER, request)
    assert built.returncode == 0 and built.stdout.startswith(b'\x7fELF'), (
        label, built.returncode, built.stderr[-400:])
    with TemporaryDirectory() as directory:
        image = Path(directory) / 'test.elf'
        image.write_bytes(built.stdout)
        result = execute(image, data)
    assert (result.returncode, result.stdout) == (0, expected), (
        label, result.returncode, result.stdout[:80], result.stderr[-400:])
    return built.stdout

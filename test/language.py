"""Exercise the current compiler with arbitrary stream data and RV64I states."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

from machine import instructions, snapshots, states
from runtime import core, syntax, trees


COMPILER = Path('build/Verto.elf')
FIXTURES = Path(__file__).resolve().parent / 'runtime'


def run(image, data):
    child = subprocess.run(['build/run', image], input=data, capture_output=True, timeout=120)
    if child.returncode not in (0, 1):
        raise RuntimeError(image, child.returncode, child.stderr[:200])
    stats = json.loads(child.stderr)
    if (stats['status'] != child.returncode or stats['size'] != len(child.stdout)
            or (child.returncode and child.stdout)):
        raise RuntimeError(image, stats, child.stdout[:60])
    return child.returncode, child.stdout, stats['marker']


def compile_program(source, error=None):
    status, image, marker = run(COMPILER, source)
    if error:
        result, diagnostic, _ = run(COMPILER, b'\x02' + source)
        if status != 1 or result or not diagnostic.startswith(error.encode() + b' '):
            raise ValueError(error, status, diagnostic[:140], source[:200])
    elif status or not image.startswith(b'\x7fELF'):
        raise ValueError('failed to compile', marker, source[:200])
    return image


def streams(image):
    data = bytes(range(256)) * 256
    cases = {
        'Reverse': [(b'', b''), (b'X', b'X'), (data, data[::-1])],
        'DoubleReverse': [(data, data)],
        'Fields': [(b'ABCD', b'BAABCD')],
        'Force': [(b'K', b'K')],
        'FreeList': [(b'', b'E'), (b'AB', b'AAB'), (b'BA', b'BBA')],
        'LateFailure': [(b'F', None), (b'P', b'P')],
        'Sharing': [(b'', None), (data, b'LRLR')],
        'Unobserved': [(b'D', b'Y'), (b'S', b'S'), (b'W', b'N'), (b'F', None)],
        'Walk': [(b'', b'OK'), (data, b'OK')],
    }
    for name, inputs in cases.items():
        image.write_bytes(compile_program((FIXTURES / (name + '.vt')).read_bytes()))
        for payload, expected in inputs:
            status, output, marker = run(image, payload)
            if (status, output) != ((1, b'') if expected is None else (0, expected)):
                raise ValueError(name, payload[:16], output[:16], status, marker)
    print('PASS stream programs', len(cases))


def main():
    with tempfile.TemporaryDirectory() as tmp:
        image = Path(tmp) / 'program.elf'
        core.verify(image, compile_program, run)
        syntax.verify(image, COMPILER, run)
        streams(image)
        trees.verify(image, compile_program, run)
    instructions.verify()
    snapshots.verify(compile_program)
    states.verify(compile_program)


if __name__ == '__main__':
    main()

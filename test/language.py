"""Exercise the native compiler with arbitrary stream data."""
from pathlib import Path
import tempfile

from native import COMPILER, SUFFIX, compile_program, stream as run
from runtime import core, syntax, trees

FIXTURES = Path(__file__).resolve().parent / 'runtime'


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
        image = Path(tmp) / ('program' + SUFFIX)
        core.verify(image, compile_program, run)
        syntax.verify(image, COMPILER, run)
        streams(image)
        trees.verify(image, compile_program, run)

if __name__ == "__main__":
    main()

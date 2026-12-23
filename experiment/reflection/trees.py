"""Transport ordinary pairs and empty trees to the reflection experiments."""
from pathlib import Path
from subprocess import run

BUILD = Path(__file__).resolve().parents[2] / 'build'


def seq(*values):
    tail = None
    for value in reversed(values):
        tail = value, tail
    return tail


def items(tree):
    while tree is not None:
        head, tree = tree
        yield head


def path(steps):
    token = {'L': None, 'R': seq(None)}
    return seq(*(token[step] for step in steps))


def encode(tree):
    if tree is None:
        return b'\0'
    left, right = tree
    return b'\1' + encode(left) + encode(right)


def decode(data):
    stream = iter(data)

    def read():
        byte = next(stream)
        if byte == 0:
            return None
        if byte == 1:
            return read(), read()
        raise ValueError('invalid tree token')

    tree = read()
    if next(stream, None) is not None:
        raise ValueError('trailing tree data')
    return tree


def execute(target, data=b'', *, reject=False):
    image = BUILD / 'experiment' / (target + '.elf')
    proc = run([BUILD / 'run', image], input=data, capture_output=True, timeout=30)
    if proc.returncode != int(reject) or (reject and proc.stdout):
        raise RuntimeError(image, proc.returncode, data[:80], proc.stderr[-500:])
    return proc.stdout


def direct(op, *args, reject=False):
    code = {'At': 0, 'Read': 1, 'Put': 2, 'Write': 3}[op]
    result = execute('direct', bytes([code]) + encode(seq(*args)), reject=reject)
    if not reject:
        return decode(result)


def rewrite(rows, subject):
    return decode(execute('bare', encode((rows, subject))))


def observe(rows, subject, steps):
    value, = items(rewrite(rows, seq(subject, path(steps))))
    return value


def reflect(rows):
    return decode(execute('reflect', encode(rows)))

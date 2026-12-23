"""Read headerless .vt source via Reader.Compile and Export.vt."""
from pathlib import Path
import subprocess

BUILD = Path(__file__).resolve().parents[2] / 'build'


def execute(name, payload=b''):
    image = BUILD / 'experiment' / (name + '.elf')
    proc = subprocess.run([BUILD / 'run', image], input=payload,
                          capture_output=True, timeout=240)
    if proc.returncode:
        raise ValueError(name, proc.returncode, proc.stderr[-500:])
    return proc.stdout


def load(source: bytes):
    """Return (head, argument pattern, body) in source order, with local keys."""
    stream = iter(execute('reader', source))
    rows = []

    def marked():
        tag = next(stream)
        if tag not in (0, 1):
            raise ValueError('invalid reader frame')
        return tag == 1

    def name():
        key = bytearray()
        while marked():
            key.append(next(stream))
        return bytes(key)

    def term(pattern):
        tag = next(stream)
        if tag == 0:
            return None
        if tag == 1:
            return ('p', term(pattern), term(pattern))
        if tag == 2:
            # Prefix the Reader key with its clause scope. Keys are opaque,
            # including any embedded zeros of the private wildcard namespace.
            return ('v', len(rows).to_bytes(4, 'big') + name())
        if tag == 3 and not pattern:
            return ('c', name().decode('ascii'), term(False))
        raise ValueError('unsupported tree form', tag)

    try:
        while marked():
            rows.append((name().decode('ascii'), term(True), term(False)))
    except StopIteration as error:
        raise ValueError('truncated reader output') from error
    if next(stream, None) is not None:
        raise ValueError('extra reader data')
    return rows

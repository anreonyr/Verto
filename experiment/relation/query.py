"""Wire.vt transport. All rule selection and solving happens in the RV64I program."""
from dataclasses import dataclass
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = ROOT / 'build/run'


@dataclass(frozen=True)
class V:
    key: bytes


@dataclass(frozen=True)
class Call:
    name: bytes
    ports: tuple


@dataclass(frozen=True)
class Miss:
    pattern: object
    arguments: object


@dataclass(frozen=True)
class Outcome:
    args: object
    value: object
    calls: tuple
    exclusions: tuple


def seq(*items):
    result = None
    for x in reversed(items):
        result = x, result
    return result


def unseq(t):
    while isinstance(t, tuple):
        x, t = t
        yield x
    if t is not None:
        raise ValueError('expected a closed list')


def string(key):
    return b''.join(bytes((1, b)) for b in key) + b'\0'


def send(t):
    if t is None:
        return b'\0'
    if isinstance(t, tuple):
        a, b = t
        return b'\1' + send(a) + send(b)
    if type(t) is int:
        t = str(t).encode('ascii')
    if isinstance(t, bytes):
        return b'\2' + string(t)
    if isinstance(t, V):
        return b'\3' + string(t.key)
    if isinstance(t, Call):
        return b'\4' + string(t.name) + send(t.ports)
    if isinstance(t, Miss):
        return b'\5' + send(t.pattern) + send(t.arguments)
    raise TypeError(t)


def read(data):
    stream = iter(data)

    def unpack():
        key = bytearray()
        while marker := next(stream):
            if marker != 1:
                raise ValueError('invalid string marker')
            key.append(next(stream))
        return bytes(key)

    def term():
        tag = next(stream)
        if tag == 0:
            return None
        if tag == 1:
            return term(), term()
        if tag == 2:
            # Display short decimals as numbers only if this preserves spelling.
            key = unpack()
            if key.isdigit() and len(key) < 10 and (len(key) == 1 or key[0] != 48):
                return int(key)
            return key
        if tag == 3:
            return V(unpack())
        if tag == 4:
            return Call(unpack(), term())
        if tag == 5:
            return Miss(term(), term())
        raise ValueError('unknown term tag', tag)

    try:
        result = term()
    except StopIteration as exc:
        raise ValueError('incomplete term') from exc
    if next(stream, None) is not None:
        raise ValueError('trailing bytes')
    return result


def leaves(t):
    if isinstance(t, tuple):
        yield from leaves(t[0])
        yield from leaves(t[1])
    elif isinstance(t, (Call, Miss)):
        yield t
    elif t is not None:
        raise ValueError('unknown constraint')


def decode(state):
    _, branches = read(state)
    for (args, value), constraints in unseq(branches):
        terms = list(leaves(constraints))
        yield Outcome(args, value, tuple(t for t in terms if isinstance(t, Call)),
                      tuple(t for t in terms if isinstance(t, Miss)))


class Query:
    def __init__(self, plain=False):
        self.exe = ROOT / 'build/experiment' / ('plain.elf' if plain else 'proved.elf')
        if not RUN.exists() or not self.exe.exists():
            raise FileNotFoundError('build the experiment first', self.exe)

    def raw(self, packet, reject=False):
        p = subprocess.run([RUN, self.exe], input=packet, capture_output=True, timeout=45)
        if p.returncode != int(reject) or (reject and p.stdout):
            raise RuntimeError(self.exe.name, packet[:80], p.returncode, p.stderr[-300:])
        return p.stdout

    def start(self, src, head, args, value):
        return self.raw(b'I' + string(head.encode()) + send((args, value)) + src.encode())

    def law(self, src, head):
        result = self.raw(b'L' + string(head.encode()) + src.encode())
        return {b'': None, b'\0': False, b'\1': True}[result]

    def step(self, state, fork=False):
        return self.raw((b'E' if fork else b'D') + state)

    def refine(self, state, args, value):
        return self.raw(b'R' + send((args, value)) + state)

    def run(self, state, limit, fork=False):
        for _ in range(limit):
            if not any(branch.calls for branch in decode(state)):
                break
            after = self.step(state, fork)
            if after == state:
                break
            state = after
        return state

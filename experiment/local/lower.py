"""Compile a linear pure-tree Verto entry to a prefix tree on standard output."""
import argparse
from itertools import count
from pathlib import Path
import sys

import reader


class Term:
    """Each set bit identifies a free parameter at compile time."""
    __slots__ = ('l', 'r', 'mask')

    def __init__(self, left=None, right=None, mask=0):
        self.l, self.r, self.mask = left, right, mask

    def __call__(self, *args):
        t = self
        for x in args:
            t = Term(t, x, t.mask | x.mask)
        return t

    def bytes(self):
        if self.mask:
            raise ValueError('open term')
        result = bytearray()
        todo = [self]
        while todo:
            t = todo.pop()
            if t is O:
                result.append(0)
            else:
                result.append(1)
                todo.extend((t.r, t.l))
        return bytes(result)


O = Term()
K = O(O)


def share(f, g):
    return O(O(f), g)


I = share(K, K)
TRUE, FALSE = K, K(I)


def abstract(v, t):
    """Eliminate one variable by abstracting its occurrences in both branches."""
    if not v.mask & t.mask:
        return K(t)
    if t is v:
        return I
    return share(abstract(v, t.l), abstract(v, t.r))


def lam(*parts):
    result = parts[-1]
    for v in reversed(parts[:-1]):
        result = abstract(v, result)
    return result


# A data tree is O or O left right. Split it by the first or third rule.
def child(tree, side):
    return O(tree, O, FALSE if side else TRUE)


def item(xs, i):
    for _ in range(i):
        xs = child(xs, 1)
    return child(xs, 0)


def pattern(p, x, env):
    """Test shape and compile the bindings to projections on x."""
    if p is None:
        return O(x, TRUE, K(K(FALSE)))
    if p[0] == 'v':
        if p[1] in env:
            raise ValueError('nonlinear input pattern')
        env[p[1]] = x
        return TRUE
    if p[0] != 'p':
        raise ValueError('nonstructural pattern')
    left = pattern(p[1], child(x, 0), env)
    right = pattern(p[2], child(x, 1), env)
    inner = right if left is TRUE else left if right is TRUE else left(right, FALSE)
    return O(x, FALSE, K(K(inner)))


def body(b, env, library, index, fresh):
    """Demand nested calls even if their results are discarded."""
    calls = []

    def expr(t):
        if t is None:
            return O
        if t[0] == 'v':
            return env[t[1]]
        if t[0] == 'p':
            return O(expr(t[1]), expr(t[2]))
        if t[0] == 'c':
            if t[1] not in index:
                raise ValueError('undefined call ' + t[1])
            args = expr(t[2])
            slot = fresh()
            calls.append((slot, item(library, index[t[1]])(library, args)))
            return slot
        raise ValueError('unsupported expression')

    # O represents failure. O value O represents success even if value is O.
    result = O(expr(b), O)
    for slot, call in reversed(calls):
        result = O(call, O, lam(slot, fresh(), result))
    return result


def compile_rows(rows, entry):
    """Each head receives the same finite function bundle and one argument list."""
    ids = count()

    def fresh():
        return Term(mask=1 << next(ids))

    groups = {}
    for name, p, b in rows:
        groups.setdefault(name, []).append((p, b))
    index = {k: i for i, k in enumerate(groups)}
    if entry not in index:
        raise ValueError('missing entry ' + entry)
    bundle = O
    for name in reversed(groups):
        library, args = fresh(), fresh()
        code = O
        for p, b in reversed(groups[name]):
            env = {}
            test = pattern(p, args, env)
            code = test(body(b, env, library, index, fresh), code)
        bundle = O(lam(library, args, code), bundle)
    z = fresh()
    entry_point = lam(z, item(z, index[entry])(z))
    return entry_point(bundle).bytes()


def compile_source(src, entry):
    return compile_rows(reader.load(src), entry)


def data(raw):
    """Turn a raw prefix tree into a data normal form. Each pair gains a left O."""
    slots = 1
    for token in raw:
        if not slots or token > 1:
            raise ValueError('invalid input tree')
        slots += 1 if token else -1
    if slots:
        raise ValueError('incomplete input tree')
    return raw.replace(b'\1', b'\1\1\0')


def apply(program, arguments):
    return b'\1' + program + data(arguments)


def value(normal):
    """Unwrap a successful value or return None for a failed call."""
    if normal == b'\0':
        return None
    if not normal.startswith(b'\1\1\0') or normal[-1:] != b'\0':
        raise ValueError('not a completed call')
    tree = normal[3:-1].replace(b'\1\1\0', b'\1')
    if data(tree) != normal[3:-1]:
        raise ValueError('not a data normal form')
    return tree


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('entry')
    parser.add_argument('--apply', action='store_true',
                        help='apply the program to one raw argument list from stdin')
    options = parser.parse_args()
    program = compile_source(options.source.read_bytes(), options.entry)
    if options.apply:
        program = apply(program, sys.stdin.buffer.read())
    sys.stdout.buffer.write(program)

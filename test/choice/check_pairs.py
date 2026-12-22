"""Check every ordered ADD/SUB pair against two independent integer rows."""
from itertools import product
from pathlib import Path
from subprocess import PIPE, run

BUILD = Path(__file__).resolve().parents[2] / 'build'
IDENTITY = ((1, 0), (0, 1))
OPS = list(product((5, 6), (5, 6), (5, 6), ('add', 'sub')))


def apply(op, rows):
    dst, x, y, kind = op
    a, b = rows[x - 5], rows[y - 5]
    changed = tuple(i + j if kind == 'add' else i - j for i, j in zip(a, b))
    return (changed, rows[1]) if dst == 5 else (rows[0], changed)


def flattened(rows):
    # Deliberately discard coefficient boundaries to quantify the ambiguity.
    return ''.join(('+' if k > 0 else '-') * abs(k) for row in rows for k in row)


def check(table):
    assert len(table) == 3 * len(OPS) ** 2
    accepted = collisions = 0
    for i, (p, q) in enumerate(product(OPS, repeat=2)):
        forward = apply(q, apply(p, IDENTITY))
        backward = apply(p, apply(q, IDENTITY))
        left, right = forward == IDENTITY, backward == IDENTITY
        expect = bytes(89 if yes else 78 for yes in (left and right, left, right))
        got = table[3*i:3*i+3]
        assert got == expect, (p, q, got, expect, forward, backward)
        accepted += left and right
        flat = flattened(forward) == flattened(backward) == flattened(IDENTITY)
        collisions += flat and not (left and right)
        if p == (5, 5, 5, 'add') and q == (6, 5, 5, 'sub'):
            assert flat and got == b'NNN'
    assert (accepted, collisions) == (10, 8)
    print('PASS 256 ordered pairs, 10 inverses, 8 whole-Form collisions excluded, '
          '512 coefficient lookups')


if __name__ == '__main__':
    check(run([BUILD / 'run', BUILD / 'pairs.elf'],
              input=b'', stdout=PIPE, check=True).stdout)

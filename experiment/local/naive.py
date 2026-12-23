"""Single-occurrence reduction on a flat preorder string, without node sharing."""

O = b'\x00'
PAIR = b'\x01'
HEAD = PAIR * 3 + O  # (((O a) b) c), followed by the three arguments


def _end(blob, start):
    """Exclusive end of one complete subtree, with no recursion or index."""
    slots = 1
    for i in range(start, len(blob)):
        token = blob[i]
        if token > 1:
            raise ValueError('invalid tree token')
        slots += 1 if token else -1
        if not slots:
            return i + 1
    raise ValueError('incomplete tree')


def _redex(blob, outer):
    # Preorder visits parent, left, right. Its reverse visits right, left, parent.
    lo, hi = 0, len(blob)
    search = blob.find if outer else blob.rfind
    while True:
        i = search(HEAD, lo, hi)
        if i < 0:
            return -1
        # a must begin with O, (O f), or ((O u) v).
        if not blob.startswith(PAIR * 3, i + len(HEAD)):
            return i
        # HEAD ends with O and cannot overlap another occurrence of HEAD.
        if outer:
            lo = i + len(HEAD)
        else:
            hi = i


def _step(blob, i):
    a = i + len(HEAD)
    b = _end(blob, a)
    c = _end(blob, b)
    stop = _end(blob, c)
    if not blob[a]:              # O O n c -> n
        result = blob[b:c]
    elif not blob[a + 1]:        # O (O f) g x -> (f x) (g x)
        f, g, x = blob[a+2:b], blob[b:c], blob[c:stop]
        result = PAIR + PAIR + f + x + PAIR + g + x
    else:                        # O (O u v) n c -> c u v
        result = PAIR + PAIR + blob[c:stop] + blob[a+3:b]
    return blob[:i] + result + blob[stop:]


def reduce(blob: bytes, limit: int, order='outer'):
    """Return (tree bytes, steps, normal form reached) including a final check."""
    if order not in ('outer', 'inner') or limit < 0:
        raise ValueError('expected outer or inner, and a nonnegative limit')
    if _end(blob, 0) != len(blob):
        raise ValueError('trailing tree data')
    for n in range(limit + 1):
        i = _redex(blob, order == 'outer')
        if i < 0 or n == limit:
            return blob, n, i < 0
        blob = _step(blob, i)


def check():
    def app(f, *args):
        for x in args:
            f = PAIR + f + x
        return f

    k = app(O, O)
    ident = app(O, app(O, k), k)
    dup = app(O, app(O, ident), ident)
    omega = app(dup, dup)
    erase = app(k, O, omega)
    for order in ('outer', 'inner'):
        assert reduce(ident, 0, order) == (ident, 0, True)
        assert reduce(app(k, ident, O), 1, order) == (ident, 1, True)
        assert reduce(app(dup, k), 1, order) == (app(ident, k, app(ident, k)), 1, False)
        assert reduce(app(O, app(O, ident, k), k, O), 1, order) == (app(O, ident, k), 1, True)

    # Two equal subtrees, exactly one contracted per step.
    first = app(k, O, O)
    both = app(O, first, first)
    assert reduce(both, 1) == (app(O, O, first), 1, False)
    assert reduce(both, 1, 'inner') == (app(O, first, O), 1, False)
    assert reduce(both, 2) == (app(O, O, O), 2, True)
    assert reduce(erase, 1) == (O, 1, True)
    # A complete return to the same bytes proves a deterministic cycle.
    assert reduce(erase, 5, 'inner') == (erase, 5, False)
    print('PASS unshared trees: three rules, single-site steps, outer 1 step vs inner 5-step cycle')


if __name__ == '__main__':
    check()

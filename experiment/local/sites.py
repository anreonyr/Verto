"""Literal synchronous graph for small cases.

Each cell writes its own next state using a bounded part of the old graph.
Traversal, allocation, clock and final readout remain external.
"""


class Cell:
    def __init__(self, *children):
        self.children = children


def update(site):
    """Return None to wait, () to become empty, or a pair of child cells."""
    if not site.children:
        return None
    ab, c = site.children
    if not ab.children:
        return None
    oa, b = ab.children
    if not oa.children:
        return None
    o, a = oa.children
    if o.children:
        return None

    # The root is (((O a) b) c). Inspect only the head of a.
    if not a.children:
        return b.children             # copy zero or two OLD pointers
    of, q = a.children
    if not of.children:
        return Cell(q, c), Cell(b, c)  # both applications use the same c
    leaf, p = of.children
    if not leaf.children:
        return Cell(c, p), q
    return None


def _decode(blob):
    stack = []
    for byte in reversed(blob):
        if byte == 0:
            stack.append(Cell())
        elif byte == 1 and len(stack) >= 2:
            stack.append(Cell(stack.pop(), stack.pop()))
        else:
            raise ValueError('invalid binary prefix tree')
    if len(stack) != 1:
        raise ValueError('incomplete tree')
    return stack[0]


def _encode(root):
    output = bytearray()
    stack = [root]
    while stack:
        site = stack.pop()
        output.append(int(bool(site.children)))
        stack.extend(reversed(site.children))
        if len(output) > 1_000_000:
            raise RuntimeError('output limit')
    return bytes(output)


def clock(blob, limit=100, max_sites=100_000):
    root = _decode(blob)
    for tick in range(limit + 1):
        seen = set()
        stack = [root]
        writes = {}
        while stack:
            site = stack.pop()
            if site in seen:
                continue
            seen.add(site)
            if len(seen) > max_sites:
                raise RuntimeError('site limit')
            stack.extend(site.children)
            result = update(site)
            if result is not None:
                writes[site] = result

        # Do not compare output bytes: distinct transitions may form a cycle.
        if not writes:
            return _encode(root), tick
        if tick == limit:
            break
        for site, children in writes.items():
            site.children = children
    raise RuntimeError('unfinished clock')

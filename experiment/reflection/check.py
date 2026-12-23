"""Verify occurrence identity, reading and self-editing with generated inputs."""
from functools import lru_cache

from trees import decode, direct, encode, execute, items, observe, path, reflect, rewrite, seq


def occurrences():
    a, b = None, seq(None)
    pair = seq(a, a)
    slot, first, second = map(path, ('R', 'LL', 'LRL'))
    # Retain one of two equal occurrences. Only writing reveals which one.
    x, y = (pair, first), (pair, second)
    assert direct('Read', x, slot) == direct('Read', y, slot) == a
    assert direct('At', x, slot) != direct('At', y, slot)
    assert direct('Write', x, slot, b) == (seq(b, a), first)
    assert direct('Write', y, slot, b) == (seq(a, b), second)

    # The address still works after insertion, but now selects the first old A.
    inserted = (seq(b, a, a), second)
    assert direct('Read', inserted, slot) == a
    assert direct('Write', inserted, slot, b)[0] == seq(b, b, a)
    assert direct('Put', inserted, path('LRRL'), b)[0] == seq(b, a, b)

    root = (pair, None)
    assert direct('Read', root, slot) == root
    self_ref = (pair, slot)
    assert direct('At', self_ref, slot) == direct('Read', self_ref, slot) == slot
    changed = direct('Write', self_ref, slot, second)
    assert changed == y and direct('Write', changed, slot, b) == (seq(a, b), second)
    cycle = (path('R'), path('L'))
    for step in ('L', 'R'):
        assert direct('Read', cycle, path(step)) == path(step)

    # Invalid access must fail rather than report a successfully read empty tree.
    direct('At', None, path('L'), reject=True)
    direct('Put', None, path('R'), a, reject=True)
    direct('At', pair, seq(seq(None, None)), reject=True)
    direct('Read', (pair, path('LLR')), slot, reject=True)
    # R enters the stored five-step path. Four more steps leave its last item.
    assert direct('Read', (pair, path('RRRRR')), slot) == slot
    print('PASS equal occurrences, stale paths, root, self, two-cycle and invalid paths')


def reflection():
    before = execute('image')
    after = execute('reflect', before)
    w, v = decode(before), decode(after)
    assert encode(w) == before and encode(v) == after
    assert len(before) == len(after) == 321
    assert [i for i, (a, b) in enumerate(zip(before, after)) if a != b] == [30, 31]
    assert before[30:32] == b'\0\1' and after[30:32] == b'\1\0'
    assert rewrite(w, w) == rewrite(w, v) == rewrite(v, v) == reflect(v) == v

    end, left, right, change = items(w)
    end2, altered, right2, change2 = items(v)
    assert end == end2 and left != altered and right == right2 and change == change2
    assert observe(w, w, 'RL') == left and observe(w, v, 'RL') == altered
    assert observe(v, w, 'RL') == observe(v, v, 'RL') == seq(right, change)
    a, b = None, seq(None)
    assert observe(w, (a, b), 'L') == a and observe(v, (a, b), 'L') == b
    assert observe(w, (a, b), 'R') == observe(v, (a, b), 'R') == b

    # Remove the fourth row. Then test its guard in unrelated contexts.
    three = seq(end, left, right)
    assert reflect(three) == three
    assert rewrite(w, seq(a, left, b, a)) == seq(a, altered, b, a)
    assert rewrite(w, seq(a, b, b, a)) == seq(a, b, b, a)

    # Only this specific replacement is inverted.
    pattern, template = items(change)
    backward = seq(template, pattern)
    back = reflect(seq(end, altered, right, backward))
    assert back == seq(end, left, right, backward)
    assert reflect(back) == back and observe(back, (a, b), 'L') == a
    assert rewrite(seq(backward), v) == w
    print('PASS self-edit of row 2 at offsets 30, 31, preserved row 4, guard and inverse')
    return w


@lru_cache(None)
def shapes(n):
    if not n:
        return [None]
    return [(a, b) for i in range(n) for a in shapes(i) for b in shapes(n - i - 1)]


def positions(tree, prefix=''):
    yield prefix, tree
    if tree is not None:
        yield from positions(tree[0], prefix + 'L')
        yield from positions(tree[1], prefix + 'R')


def patch(tree, steps, value):
    if not steps:
        return value
    a, b = tree
    if steps[0] == 'L':
        return patch(a, steps[1:], value), b
    return a, patch(b, steps[1:], value)


def exhaustive(w):
    trees = [tree for n in range(5) for tree in shapes(n)]
    assert len(set(trees)) == len(trees) == 23
    count = 0
    for tree in trees:
        for steps, sub in positions(tree):
            count += 1
            address = path(steps)
            assert direct('At', tree, address) == observe(w, tree, steps) == sub
            replacement = seq(None) if sub is None else None
            assert direct('Put', tree, address, replacement) == patch(tree, steps, replacement)
    assert count == 175
    print('PASS 23 binary trees of at most four pairs, 175 occurrences')

    count = 0
    for steps, sub in positions(w):
        assert observe(w, w, steps) == sub, steps
        count += 1
    assert count == 321
    print('PASS all 321 occurrences in the rule tree read using its own rows')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable Python assertions to run this check')
    assert execute('example') == bytes([1, 1, 1, 0, 1])
    occurrences()
    exhaustive(reflection())

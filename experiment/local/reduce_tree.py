"""Demand-driven application trees. The two uses of x in a contraction
share one node. No source language or data decoder is needed here.
"""
from array import array


def normal(blob, budget=3_000_000, output_limit=8_000_000):
    # Node zero is empty. Other nodes start as applications. After reduction
    # any of them can become empty. Degrees 0, 1 and 2 expose O, O a and O a b.
    # Degree 3 means the head still needs work.
    left, right = array('I', [0]), array('I', [0])
    degree = bytearray([0])

    def pair(a, b):
        i = len(left)
        left.append(a)
        right.append(b)
        degree.append(min(3, degree[a] + 1))
        return i

    pending = []
    for token in reversed(blob):
        if token == 0:
            pending.append(0)
        elif token == 1 and len(pending) >= 2:
            pending.append(pair(pending.pop(), pending.pop()))
        else:
            raise ValueError('invalid tree')
    if len(pending) != 1:
        raise ValueError('incomplete tree')
    initial = len(left) - 1
    steps = [0, 0, 0]

    def expose(root):
        nonlocal budget
        wait = [root]
        while wait:
            i = wait[-1]
            if degree[i] < 3:
                wait.pop()
                continue
            fn = left[i]
            if degree[fn] == 3:
                wait.append(fn)
                continue
            if degree[fn] < 2:
                degree[i] = degree[fn] + 1
                continue

            # i = (((O a) b) c). Force only the parts needed by the rule.
            a, b, c = right[left[fn]], right[fn], right[i]
            d = degree[a]
            if d == 3:
                wait.append(a)
                continue
            if d == 0 and degree[b] == 3:
                wait.append(b)
                continue
            if budget <= 0:
                raise RuntimeError('unfinished reduction: budget exhausted')
            budget -= 1
            steps[d] += 1
            if d == 0:      # O O b c -> b
                left[i], right[i], degree[i] = left[b], right[b], degree[b]
            elif d == 1:    # O (O f) b c -> (f c) (b c)
                left[i], right[i] = pair(right[a], c), pair(b, c)
            else:           # O (O p q) b c -> c p q
                left[i], right[i] = pair(c, right[left[a]]), right[a]

    out = bytearray()
    while pending:
        x = pending.pop()
        expose(x)
        if len(out) >= output_limit:
            raise RuntimeError('output limit')
        if degree[x]:
            out.append(1)
            pending.extend((right[x], left[x]))
        else:
            out.append(0)
    return bytes(out), (tuple(steps), initial, len(left) - 1)


if __name__ == '__main__':
    import sys
    result, stats = normal(sys.stdin.buffer.read())
    sys.stdout.buffer.write(result)
    print(stats, file=sys.stderr)

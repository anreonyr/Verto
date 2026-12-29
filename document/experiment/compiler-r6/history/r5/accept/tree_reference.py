"""Finite data-only reference for the Verto v2 tree notation.

python3 accept/tree_reference.py --max-pairs 5

None represents Nil, one lowercase letter an Atom, and a binary tuple a
Pair in this Python test. Only a and b are used in the enumeration. This
does not parse Verto programs, invoke the compiler or translate source.
Grouping and whitespace are transparent and excluded from the count of
canonical spellings. An explicit tail here can only be a literal atom.
"""
from argparse import ArgumentParser
from math import comb

ATOMS = ('a', 'b')


def render(tree):
    if tree is None:
        return '~'
    if isinstance(tree, str):
        return tree
    heads = []
    while isinstance(tree, tuple):
        left, tree = tree
        heads.append(render(left))
    end = '' if tree is None else ' : ' + tree
    return '[' + ', '.join(heads) + end + ']'


def parse(text):
    """Independent recursive descent for the ground-data fragment."""
    chars = iter(''.join(text.split()))
    look = next(chars, '')

    def take():
        nonlocal look
        value = look
        look = next(chars, '')
        return value

    def expect(ch):
        if take() != ch:
            raise ValueError(text)

    def term():
        token = take()
        if token == '~':
            return None
        if 'a' <= token <= 'z':
            return token
        if token == '(':
            item = term()
            expect(')')
            return item
        if token != '[':
            raise ValueError(text)
        return more()

    def more():
        head = term()
        tag = take()
        if tag == ']':
            return (head, None)
        if tag == ',':
            return (head, more())
        if tag == ':':
            tail = term()
            if not isinstance(tail, str):
                raise ValueError(text)
            expect(']')
            return (head, tail)
        raise ValueError(text)

    result = term()
    if look:
        raise ValueError(text)
    return result


def require(ok, evidence):
    if not ok:
        raise AssertionError(evidence)


def reject(text):
    try:
        parse(text)
    except ValueError:
        return
    raise AssertionError(('unexpected acceptance', text))


def examples():
    for text, tree in [
        ('~', None),
        ('[~]', (None, None)),
        ('[[~]]', ((None, None), None)),
        ('[x]', ('x', None)),
        ('[x, ~]', ('x', (None, None))),
        ('[a : b]', ('a', 'b')),
        ('[a, b]', ('a', ('b', None))),
        ('[a, b : c]', ('a', ('b', 'c'))),
        ('[[a : b] : c]', (('a', 'b'), 'c')),
        ('[[a : b], c : d]', (('a', 'b'), ('c', 'd'))),
    ]:
        require(parse(text) == tree and render(tree) == text, text)
    for src, dst in [('(~)', '~'), ('((a))', 'a'), ('[a:(b)]', '[a : b]'),
                     ('[(a), ([b])]', '[a, [b]]')]:
        require(render(parse(src)) == dst, src)
    for src in ['', '[]', '()', '(x, y)', '(x : y)', '[x,]', '[: x]',
                '[x : y : z]', '[x : y, z]', '[a, b : (~)]', '[x : (([a, b]))]',
                '[x : [a : b]]', '[a b]', '[a] b']:
        reject(src)


def enumerate_data(limit):
    # Enumerate both domains independently. A binary tree spends one
    # Pair at each split. A bracket body spends one Pair per head,
    # with either an ending or a comma followed by another body.
    trees = [[None, *ATOMS]]
    words = [['~', *ATOMS]]
    bodies = [[]]
    endings = [''] + [' : ' + atom for atom in ATOMS]
    total = redundant = 0
    for n in range(limit + 1):
        if n:
            trees.append([(l, r) for i in range(n) for l in trees[i]
                          for r in trees[n - 1 - i]])
            rows = [head + end for head in words[n - 1] for end in endings]
            rows.extend(head + ', ' + rest for i in range(n - 1)
                        for head in words[i] for rest in bodies[n - 1 - i])
            bodies.append(rows)
            words.append(['[' + row + ']' for row in rows])

        # Catalan tree shapes times three possible labels at each leaf.
        expected = comb(2*n, n) // (n + 1) * (len(ATOMS) + 1)**(n + 1)
        for items in (trees[n], words[n]):
            require(len(items) == len(set(items)) == expected, ('cardinality', n))

        rendered = {}
        for tree in trees[n]:
            text = render(tree)
            require(text not in rendered, ('collision', tree, text))
            rendered[text] = tree
            require(parse(text) == tree, ('tree round trip', tree))
            if n and not isinstance(tree[1], str):
                left, right = map(render, tree)
                reject('[' + left + ' : ' + right + ']')
                reject('[' + left + ' : (' + right + ')]')
                redundant += 2
        require(set(rendered) == set(words[n]), ('different domains', n))
        for text in words[n]:
            require(render(parse(text)) == text, ('text round trip', text))
        total += expected
        print(f'Pairs={n} trees={expected} canonical={len(rendered)}')
    print(f'PASS {total} trees, {total} canonical spellings, '
          f'{redundant} redundant tails rejected, 0 collisions. Data model only.')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--max-pairs', type=int, choices=range(6), default=5)
    args = parser.parse_args()
    examples()
    enumerate_data(args.max_pairs)

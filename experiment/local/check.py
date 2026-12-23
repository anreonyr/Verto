"""Cross-check the three-rule reducers, translated programs and native Verto."""
import argparse
from functools import lru_cache
from pathlib import Path
import random
import subprocess
from tempfile import TemporaryDirectory

import lower
import naive
import reader
import sites
from demo import HERE, REF, O, execute, pair, report, seq
from reduce_tree import normal


def run(cmd, payload=b'', status=0, timeout=120):
    proc = subprocess.run(cmd, input=payload, capture_output=True, timeout=timeout)
    if proc.returncode != status:
        raise RuntimeError(cmd, proc.returncode, proc.stderr[-500:])
    return proc.stdout, proc.stderr.decode(errors='replace').strip()


def build_reducers(tmp):
    for name in ('wave', 'demand'):
        run(['c++', '-O3', '-std=c++17', '-Wall', '-Wextra', '-pedantic',
             HERE / (name + '.cpp'), '-o', tmp / name])


def term(f, *args):
    for arg in args:
        f = pair(f, arg)
    return f


@lru_cache(None)
def trees(n):
    """All ordered binary trees with exactly n pairs."""
    if n == 0:
        return [O]
    return [pair(x, y) for k in range(n) for x in trees(k) for y in trees(n - 1 - k)]


def small_trees():
    count = 0
    for size in range(10):
        for tree in trees(size):
            expected, _, done = naive.reduce(tree, 200)
            assert done and normal(tree)[0] == sites.clock(tree)[0] == expected, tree
            count += 1
    assert count == 6918
    print('PASS unshared, shared and synchronous reductions on all', count, 'trees with 0..9 pairs')


def raw_trees(tmp):
    k = term(O, O)
    identity = term(O, term(O, k), k)
    duplicate = term(O, term(O, identity), identity)
    omega = term(duplicate, duplicate)
    erase = term(k, O, omega)
    delayed = term(k, term(k, O, k), identity)
    assert sites.clock(delayed) == (O, 2)

    # In particular, the source reducer must not demand a discarded argument.
    native = [
        (O, O), (k, k), (identity, identity),
        (term(k, k, O), k),
        (term(identity, k), k),
        (term(O, term(O, k, O), O, k), k),
        (term(k, k, omega), k),
        (term(k, k, omega, O, k), O),
        (term(O, term(identity, O), k, omega), k),
        (term(O, term(identity, k), term(identity, O)), term(O, k, O)),
    ]
    for tree, expected in native:
        assert execute('local', tree) == expected, tree
    print('PASS Local.vt on', len(native), 'known reductions')

    rng = random.Random(517)

    def random_tree(n):
        if n == 0:
            return O
        size = rng.randrange(n)
        return pair(random_tree(size), random_tree(n - 1 - size))

    cases = [erase, term(identity, k), term(O, term(O, k, O), O, k), delayed]
    cases.extend(random_tree(rng.randrange(3, 70)) for _ in range(72))
    for tree in cases:
        expected, _, done = naive.reduce(tree, 500)
        assert done and normal(tree)[0] == expected, tree
        assert execute('local', tree) == expected, tree
        for name in ('wave', 'demand'):
            assert run([tmp / name], tree)[0] == expected, (name, tree)
        result, rounds = sites.clock(tree)
        shared, stats = run([tmp / 'wave', '100', 'snapshot'], tree)
        assert result == shared == expected, tree
        assert stats.split()[0] == f'rounds={rounds}', (tree, stats)

    # A round limit is not a normal form, even if the same tree recurs.
    for mode in ([], ['snapshot']):
        output, stats = run([tmp / 'wave', '8', *mode], omega, status=2)
        assert not output and 'normal=0' in stats and 'rounds=8' in stats.split(), stats
    print('PASS', len(cases), 'raw trees, snapshot rounds and both wave bounds')
    return erase


def malformed(tmp):
    for tree in (b'', b'\1', b'\1\0', b'\0\0', b'\2'):
        for decode in (normal, sites.clock, lower.data, lambda t: naive.reduce(t, 0)):
            try:
                decode(tree)
            except ValueError:
                continue
            raise AssertionError((decode, tree))
        for name in ('wave', 'demand'):
            assert not run([tmp / name], tree, status=1)[0], (name, tree)
    for limit in ('-1', '5x', '1.5'):
        assert not run([tmp / 'wave', limit], O, status=1)[0], limit
    print('PASS malformed prefix trees and invalid wave limits rejected')


def source_tests(images):
    source = (REF / 'Rewrite.vt').read_bytes()
    rows = reader.load(source)
    assert len(rows) == 17 and len({name for name, _, _ in rows}) == 8
    assert lower.compile_rows(rows, 'Rewrite') == images['rewrite']
    reflect = (HERE / 'Self.vt').read_bytes() + source
    assert lower.compile_source(reflect, 'Reflect') == images['reflect']
    assert lower.compile_source((HERE / 'Local.vt').read_bytes(), 'Normal') == images['local']
    print('PASS Reader on 17 clauses and 8 heads, compiled Rewrite, Reflect and Normal')

    a, b = O, seq(O)
    fixtures = [
        ('F x => x', seq(O), O),
        ('F x => x', seq(b), b),
        ('F x => x', O, None),
        ('F (a : b) => (b : a)', seq(pair(a, b)), pair(b, a)),
        ('F (a : b) => a', seq(O), None),
        ('F (a,b) => (b,a,b)', seq(seq(a, b)), seq(b, a, b)),
        ('F s :: (a,b) => s{a => b,b => a}', seq(seq(a, b)), seq(b, a)),
        ('F () => (())\nF x => ()', seq(O), b),
        ('F x => ()\nF () => (())', seq(O), O),
        ('F () => G (())\nF x => ()\nG () => ()', seq(O), None),
        ('F x => Drop(G(x))\nDrop _ => ()\nG () => ()', seq(b), None),
        ('F x => (G(x),x)\nG () => ()', seq(b), None),
        ('F () => ()\nF (a : b) => F b', seq(seq(a, b, a)), O),
        ('F (a : b) => G b\nF () => ()\nG (a : b) => F b\nG () => (())', seq(seq(a, b, a)), b),
    ]
    for text, args, expected in fixtures:
        program = lower.compile_source((text + '\n').encode(), 'F')
        expression = lower.apply(program, args)
        assert lower.value(normal(expression)[0]) == expected, text
        assert lower.value(execute('local', expression)) == expected, text
    rejected = ['F 0 => ()', 'F #x => x', 'F x => Missing x', 'F x x => x']
    for text in rejected:
        try:
            lower.compile_source((text + '\n').encode(), 'F')
        except ValueError:
            continue
        raise AssertionError(text)
    print('PASS', len(fixtures), 'source cases including strict failure and recursion,',
          len(rejected), 'rejected sources')


def observations(images):
    before, after = images['before'], images['after']
    left, right = O, seq(O)
    cases = [(before, before), (after, after), (before, after), (O, before)]
    for rules in (before, after):
        for path in ((), (left,), (right,), (right, left), (right, right), (right, right, left)):
            cases.append((rules, seq(rules, seq(*path))))
    for i, (rules, tree) in enumerate(cases):
        expression = lower.apply(images['rewrite'], seq(rules, tree))
        answer = lower.value(normal(expression)[0])
        if i < 4:
            assert answer == (before if i == 3 else after), i
        assert answer == execute('bare', pair(rules, tree)), i
    print('PASS', len(cases), 'observations against the original RV64I Rewrite')


def normalization(tmp, images, erase, full):
    query, expected = images['query'], images['answer']
    for name in ('demand', 'wave'):
        result, stats = run([tmp / name], query)
        assert result == expected, name
        print('PASS', name, stats)
    result, stats = run([tmp / 'wave', '100000', 'snapshot'], query)
    assert result == expected
    print('PASS snapshot', stats)

    # Each encoded Normal returns one success wrapper. Only the external
    # observer removes it, after reduction has finished.
    def lift(tree):
        return lower.apply(images['local'], seq(tree))

    for tree in (O, erase, lift(O)):
        result, stats = run([tmp / 'demand'], lift(tree))
        assert lower.value(result) == normal(tree)[0]
        print('PASS encoded Normal on', len(tree), 'input symbols', stats)
    assert lift(query) == images['nested']
    if full:
        build = HERE.parents[1] / 'build'
        result, _ = run([build / 'run', build / 'experiment' / 'local.elf'], query, timeout=900)
        assert result == expected
        print('PASS Local.vt on the full query')
        result, stats = run([tmp / 'demand'], images['nested'], timeout=900)
        assert lower.value(result) == expected
        print('PASS encoded Normal on the full query', stats)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--full', action='store_true',
                     help='also run native Local.vt and encoded Normal on the full query')
    opts = cli.parse_args()
    if not __debug__:
        cli.error('enable assertions')
    images = report()
    with TemporaryDirectory() as directory:
        tmp = Path(directory)
        build_reducers(tmp)
        small_trees()
        erase = raw_trees(tmp)
        malformed(tmp)
        source_tests(images)
        observations(images)
        normalization(tmp, images, erase, opts.full)


if __name__ == '__main__':
    main()

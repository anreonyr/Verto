"""Check the relation programs against direct list decompositions and native Verto."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import forward
from query import HERE, ROOT, RUN, Call, Miss, Outcome, Query, V, decode, read, send, seq, string, unseq

ADD = (HERE / 'Add.vt').read_text()
APPEND = (HERE / 'Append.vt').read_text()
ORDERED = (HERE / 'Ordered.vt').read_text()
TRANSFER = (HERE / 'Transfer.vt').read_text()
x, y, z = V(b'x'), V(b'y'), V(b'z')
INPUTS = seq(x, y)


def done(args, value):
    return Outcome(args, value, (), ())


def outputs(state):
    return list(decode(state))


def solve(q, src, args, result, head='F'):
    return outputs(q.run(q.start(src, head, args, result), 16))


def explore(q, state, layers):
    # Each layer starts a new machine. The static rules survive unchanged.
    rules = read(state)[0]
    for _ in range(layers):
        assert send(read(state)) == state
        state = q.step(state, fork=True)
        assert read(state)[0] == rules
    return state


def cuts(word):
    return [done(seq(seq(*word[i:]), seq(*reversed(word[:i]))), seq(*word))
            for i in range(len(word) + 1)]


def transfer(q, a, b, r):
    return q.start(TRANSFER, 'Transfer', seq(a, b, r), r)


def project(state):
    for branch in decode(state):
        a, b, r = unseq(branch.args)
        assert r == branch.value and not branch.calls and not branch.exclusions
        yield done(seq(a, b), r)


def binary_words():
    for size in range(5):
        yield from product((0, 1), repeat=size)


def decompositions(proved, plain):
    targets = [*binary_words(), (None, seq(7), 3), (1, 2, 3), (b'09', 9)]
    total = 0
    for word in targets:
        r = seq(*word)
        expected = cuts(word)
        state = proved.start(ADD, 'Add', INPUTS, r)
        if word:
            assert proved.step(state) == state
        partial = explore(proved, state, len(word))
        before = outputs(partial)
        assert before[:-1] == expected[:-1] and len(before[-1].calls) == 1
        final = proved.step(partial, fork=True)
        assert outputs(final) == expected, word
        assert proved.step(final, fork=True) == final

        linked = explore(plain, transfer(plain, x, y, r), len(word) + 1)
        assert list(project(linked)) == expected, word
        for answer in expected:
            a, b = unseq(answer.args)
            forward = plain.run(transfer(plain, a, b, z), len(word) + 1)
            assert list(project(forward)) == [answer], word
            total += 1

        # Append preserves the prefix order and consumes output through its body.
        append = plain.start(APPEND, 'Append', INPUTS, r)
        actual = outputs(plain.run(append, len(word) + 1, fork=True))
        assert actual == [done(seq(seq(*word[:i]), seq(*word[i:])), r)
                          for i in range(len(word) + 1)], word

    assert (len(targets), total) == (34, 140)
    print('PASS Add, Transfer and Append on 34 targets, 140 forward Transfer instances')


def frontier(proved, plain):
    # Four answers do not imply completion. Remove the check, then break sharing.
    word = (1, 2, 3)
    r = seq(*word)
    pending = plain.start(ADD, 'Add', INPUTS, r)
    for i in range(9):
        *ready, live = outputs(pending)
        assert ready == cuts(word)[:i] and live.calls
        if i < 8:
            pending = plain.step(pending, fork=True)
    loose = plain.start(TRANSFER, 'Transfer', seq(x, y, z), r)
    hanging = outputs(explore(plain, loose, 6))
    assert len(hanging) == 5 and sum(bool(o.calls) for o in hanging) == 1

    # Check the exact common occurrences across a recursive call.
    state = proved.start(ADD, 'Add', INPUTS, z)
    assert proved.step(state) == state
    now, later = outputs(proved.step(state, fork=True))
    a = now.args[0]
    assert isinstance(a, V) and now == done(seq(a, None), a)
    orig, pair = unseq(later.args)
    assert all(isinstance(v, V) for v in [orig, *pair, later.value])
    assert len({orig, *pair, later.value}) == 4
    assert later.calls == (Call(b'Add', (seq((pair[0], orig), pair[1]), later.value)),)

    for n in (1, 2, 4, 6):
        partial = explore(proved, state, n)
        assert [len(o.calls) for o in decode(partial)] == [0] * n + [1]
        refined = proved.refine(partial, INPUTS, r)
        assert outputs(proved.run(refined, 5, fork=True)) == cuts(word)
        exact = seq(seq(3), seq(2, 1))
        assert outputs(proved.run(proved.refine(partial, exact, z), 5)) == [done(exact, r)]

    # Refine the same saved Transfer state twice, each time from a different side.
    opened = explore(plain, transfer(plain, x, y, z), 2)
    assert [len(o.calls) for o in decode(opened)] == [0, 0, 1]
    by_output = plain.refine(opened, x, r)
    by_inputs = plain.refine(opened, seq(seq(3), seq(2, 1), x), y)
    assert list(project(plain.run(by_output, 4, fork=True))) == cuts(word)
    assert list(project(plain.run(by_inputs, 4))) == [cuts(word)[2]]
    assert not outputs(proved.start(ADD, 'Add', seq(x, seq(0)), x))
    assert not solve(proved, ADD, seq(x, 7), z, 'Add')
    args = seq(7, seq(1, 2))
    expected = [done(args, (2, (1, 7)))]
    assert solve(proved, ADD, args, z, 'Add') == expected
    assert list(project(plain.run(transfer(plain, *unseq(args), z), 5))) == expected
    print('PASS open branches, unfinished calls, shared output, late facts and improper tails')


def ordering(q):
    state = q.run(q.start(ORDERED, 'F', seq(x), 2), 3)
    branch, = outputs(state)
    assert branch.exclusions == (Miss(seq(0), branch.args),) and not branch.calls
    both = q.start(ORDERED, 'F', seq(x), y)
    assert q.step(both) == both
    assert outputs(q.step(both, fork=True)) == [done(seq(0), 1), branch]
    for a in (0, 1, 3, None, seq(0), b'09'):
        assert outputs(q.refine(state, seq(a), z)) == ([] if a == 0 else [done(seq(a), 2)])
        for v in (1, 2, 3):
            expected = [done(seq(a), v)] if v == (1 if a == 0 else 2) else []
            assert solve(q, ORDERED, seq(a), v) == expected

    # A repeated actual argument cannot simultaneously be 0 and 1.
    distinct = 'F (0,1) => 3\nF x => 4\n'
    branch, = solve(q, distinct, seq(seq(x, x)), 4)
    a, b = unseq(branch.args[0])
    assert a == b and not branch.calls and not branch.exclusions

    two = 'F 0 => 1\nF 1 => 2\nF _ => 3\n'
    state = q.run(q.start(two, 'F', seq(x), 3), 3)
    assert len(outputs(state)[0].exclusions) == 2
    assert all(not outputs(q.refine(state, seq(i), z)) for i in (0, 1))
    assert outputs(q.refine(state, seq(2), z)) == [done(seq(2), 3)]

    # Matching the first input excludes later rows, even if the body fails or loops.
    fail = 'F 0 => Only 1\nF x => 2\nOnly 0 => 3\n'
    for value in (2, x):
        assert not solve(q, fail, seq(0), value)
    state = q.run(q.start(fail, 'F', seq(x), 2), 4, fork=True)
    branch, = outputs(state)
    assert branch.exclusions and not outputs(q.refine(state, seq(0), z))
    loop = 'F 0 => F 0\nF x => 1\n'
    state = explore(q, q.start(loop, 'F', seq(x), 1), 4)
    first, second = outputs(state)
    assert first.calls and second.exclusions and not second.calls
    assert outputs(q.refine(state, seq(0), z)) == [first]
    assert outputs(q.refine(state, seq(9), z)) == [done(seq(9), 1)]
    print('PASS priority, repeated arguments, overlapping clauses, failure and divergence')


def scope(q):
    nested = 'F (a,b) => 1\nF x => 2\n'
    for key in (b'\0\0', b'\1\0', bytes([3, 4, 5, 0, 0]), b''):
        state = q.run(q.start(nested, 'F', seq(V(key)), 2), 3, fork=True)
        assert outputs(state)[0].exclusions
        assert not outputs(q.refine(state, seq(seq(7, 8)), 2))
        assert not outputs(q.refine(state, seq(seq(x, y)), z))
        assert outputs(q.refine(state, seq(7), 2)) == [done(seq(7), 2)]
    for private in (Miss(seq(0), seq(x)), Call(b'F', (seq(x), 2))):
        args = send((seq(private), 2))
        q.raw(b'I' + string(b'F') + args + nested.encode(), reject=True)
        q.raw(b'R' + args + state, reject=True)
    for src, head in [('F #x => x\n', 'F'), ('F x => G x\n', 'F'),
                      (ADD, 'Missing'), ('F @a => a\n', 'F')]:
        q.raw(b'I' + string(head.encode()) + send((seq(x), y)) + src.encode(), reject=True)
    print('PASS disjoint scopes, unsupported programs and private wire tags')


def structures(q):
    cross = 'F (a,b) => Flip (Twin(a),Twin(b))\nTwin a => (a,a)\nFlip (a,b) => (b,a)\n'
    desired = seq(seq(2, 2), seq(1, 1))
    expected = [done(seq(seq(1, 2)), desired)]
    assert solve(q, cross, seq(x), desired) == expected
    assert solve(q, cross, seq(seq(y, 2)), seq(seq(z, 2), seq(1, 1))) == expected
    assert not solve(q, cross, seq(x), seq(seq(2, 3), seq(1, 1)))
    rotate = 'F s :: (a,b) => s{a => b,b => a}\n'
    assert solve(q, rotate, seq(x), seq(1, 2)) == [done(seq(seq(2, 1)), seq(1, 2))]
    force = 'F x => (Two(x),One(x))\nTwo 1 => 2\nTwo 2 => 3\nOne 2 => 4\n'
    assert solve(q, force, seq(x), y) == [done(seq(2), seq(3, 4))]
    wait = 'F x => (Loop(x),One(x))\nLoop x => Loop x\nOne 2 => 4\n'
    assert not outputs(explore(q, q.start(wait, 'F', seq(1), y), 3))
    for cycle in ('F x => (x)\n', 'F x => Wrap(Id(x))\nWrap a => (a)\nId b => b\n'):
        assert not solve(q, cycle, seq(x), x)
    for v in (9, b'09', b'9x', None):
        assert solve(q, 'F x => x\n', seq(v), y) == [done(seq(v), v)]
    assert not solve(q, 'F 09 => 3\n', seq(9), y)
    assert solve(q, 'F 09 => 3\n', seq(b'09'), y) == [done(seq(b'09'), 3)]
    print('PASS independent instances, simultaneous edits, deferred choice, cycles and 09 / 9')


def laws(q, plain):
    fold = ADD.replace('Add', 'Fold')
    drop = 'F a () => a\nF a (x : xs) => F a xs\n'
    assert plain.law(ADD, 'Add') is None
    for src, name in [(ADD, 'Add'), (APPEND, 'Append'), (fold, 'Fold')]:
        assert q.law(src, name)
    assert not q.law(TRANSFER, 'Transfer')
    assert not q.law(ADD, 'Absent')
    for src in (drop, 'F a b => a\n', 'F x => (x : x)\n', 'F x => G x\nG x => x\n',
                'F x => x\nF (a : xs) => xs\n', 'F x y => F x x\n'):
        assert not q.law(src, 'F')
    assert outputs(q.run(q.start(fold, 'Fold', INPUTS, seq(1, 2)), 4, fork=True)) == cuts((1, 2))
    # Requiring one result pair per recursive call loses valid answers for Drop.
    bad = 'F a () _ => a\nF a (x : xs) (_ : rest) => F a xs rest\n'
    args = seq(None, seq(1))
    assert solve(plain, drop, args, None) == solve(q, drop, args, None) == [done(args, None)]
    assert not solve(plain, bad, seq(None, seq(1), None), None)
    print('PASS length check, renamed rule and non-conserving counterexample')


def native(proved, plain):
    # The repository compiler sees closed source, never a relation snapshot.
    def literal(word):
        return '(' + ','.join(map(str, word)) + ')'

    cases = []
    for word in binary_words():
        for i in range(len(word) + 1):
            a, b = word[i:], word[:i][::-1]
            cases.append((f'Main () => Add {literal(a)} {literal(b)}\n' + ADD, bytes(word)))
    cases += [
        ('Main () => Add (4,5) (1,2,3)\n' + ADD, bytes([3, 2, 1, 4, 5])),
        ('Main () => (F(0),F(1))\n' + ORDERED, bytes([1, 2])),
        ('Main () => F 0\nF 0 => Only 1\nF x => (2)\nOnly 0 => (3)\n', None),
        ('Main () => F 7\nF 0 => Only 1\nF x => (2)\nOnly 0 => (3)\n', bytes([2])),
        ('Main () => Drop(Only(1))\nDrop _ => (9)\nOnly 0 => 7\n', None),
        ('Main () => F (7,9)\nF s :: (a,b) => s{a => b,b => a}\n', bytes([9, 7])),
        ('Main () => (F(09),F(9))\nF 09 => 1\nF _ => 2\n', bytes([1, 2])),
    ]

    def check(case):
        i, (program, want) = case
        result = subprocess.run([RUN, ROOT / 'tool/seed.elf'], input=b'\n' + program.encode(),
                                capture_output=True, timeout=90, check=True)
        path = Path(tmp) / f'case-{i}.elf'
        path.write_bytes(result.stdout)
        guest = subprocess.run([RUN, path], input=b'', capture_output=True, timeout=20)
        assert (guest.returncode, guest.stdout) == (int(want is None), want or b''), program
        expected = [] if want is None else [done(seq(None), seq(*guest.stdout))]
        for machine in (proved, plain):
            assert solve(machine, program, seq(None), x, 'Main') == expected, program

    with TemporaryDirectory() as tmp, ThreadPoolExecutor(2) as pool:
        list(pool.map(check, enumerate(cases)))
    assert len(cases) == 136
    print('PASS both variants vs 136 native programs including two strict failures')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full', action='store_true', help='compare 136 native programs')
    opts = parser.parse_args()
    if not __debug__:
        parser.error('assertions must be enabled')
    forward.check(opts.full)
    proved, plain = Query(), Query(plain=True)
    for machine in (plain, proved):
        print('Checking', machine.exe.name)
        ordering(machine)
        scope(machine)
        structures(machine)
    laws(proved, plain)
    frontier(proved, plain)
    decompositions(proved, plain)
    if opts.full:
        native(proved, plain)


if __name__ == '__main__':
    main()

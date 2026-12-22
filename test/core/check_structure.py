"""Compile Core structure tests directly, then run the resulting RV64I programs."""
from itertools import product
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / 'test/core/tests'
BUILD = ROOT / 'build'


def sample(name):
    return (TESTS / (name + '.vt')).read_text()


def execute(image, data):
    return run([BUILD / 'run', image], input=data, capture_output=True, timeout=30)


def compile_source(source, reject=False):
    # Empty first line declares no public symbols.
    result = execute(BUILD / 'core.elf', ('\n' + source + '\n').encode())
    assert result.returncode == int(reject) and bool(result.stdout) != reject, (
        source, result.returncode, result.stdout[:60], result.stderr)
    return result.stdout


def check(source, data, expected):
    with TemporaryDirectory() as d:
        image = Path(d) / 'case.elf'
        image.write_bytes(compile_source(source))
        result = execute(image, data)
        assert (result.returncode, result.stdout) == (0, expected), (
            source, data, expected, result.returncode, result.stdout, result.stderr)


def structure():
    for name, data, expected in [
        ('Pieces', b'', b'OK\n'), ('Splice', b'abcd', b'cdab'),
        ('Swap', b'ab', b'ba'), ('Slots', b'abcd', b'adXbcY'),
    ]:
        check(sample(name), data, expected)
    check('Main () => Bytes "" "A" "//"\nBytes () ((*.....*.)) ((****.*..),(****.*..)) => (65)', b'', b'A')
    check('Main ((x) xs) => (x)', b'a', b'a')
    check('Main ((x) xs) => xs', b'a', b'')
    check('Main () => Head(((65,66),67))\nHead ((x) xs) => x', b'', b'AB')
    check('Main () => Copy((*.,.*))\nCopy ((*.),(.*)) => (65)', b'', b'A')
    check('Main () => (65,66)', b'', b'AB')
    check('(65,66) <= Main ()', b'', b'AB')
    check('Main () => Same((65,65))\nSame (left :: #v,#v) => (v,left)', b'', b'AA')
    check('Main ((a) (b)) => ((b) (a))', b'ab', b'ba')
    check('Main (x) => (x)\nMain x => (66)', b'ab', b'B')
    check('Main (x,y) => Pick((x,y))\nPick x y => ()\nPick (x,y) => (y,x)', b'ab', b'ba')
    check('Main () => Both (65) (66)\nBoth a b => (a b)\n' + sample('Join'), b'', b'AB')
    check('Main () => Piece((65,66),(66))\nPiece ((a) rest :: #t) #t => ((a) rest)', b'', b'AB')
    check('Main () => Piece((*..))\nPiece (* xs) => Rest(xs)\nRest (..) => (65)', b'', b'A')
    # The equivalence under test includes literal boundaries, so call the
    # ordinary recursive predicate instead of using Form as a tree oracle.
    exact = ((ROOT / 'source/Exact/Compare.vt').read_text() +
             "\nDeclareYes () => `Yes\nDeclareNo () => `No\n"
             "Score 'Yes => 89\nScore 'No => 78\n")
    check('Main () => (Score(SameTree((),(()))),Score(SameTree(*,(*))),'
          'Score(SameTree((*...),((*.),(..)))),Score(SameLength((),(()))),'
          'Score(SameLength((()),(7))),Score(SameLength((()),((),()))),'
          'Score(SameTree(((1),2),((1),2))))\n' + exact, b'', b'NNNNYNY')
    print('PASS explicit descriptor boundaries and unary slot counts')
    for x, y in product(('x', '(x,y)', '()', '(*)', '(*.)', '(())'),
                        ('y', '(y,z)', '()', '(.)', '(..*)', '(())')):
        check(f'Main (x,y,z) => Same ({x},{y}) (({x}) ({y}))\n'
              "Same x y => Exact SameTree(x,y)\nExact 'Yes => (65)\n"
              + exact, b'abc', b'A')
    for source in [
        'Main (x xs) => x', 'Main (x : xs) => x', 'Main x := y', 'Main s = (a,b) => a',
        'Main (x,,y) => y', 'Main (x,) => x', 'Main (x,y] => x', 'Main (x,y => x',
        'Main s[8] :: [a b] => s', 'Main s@8 => s', 'Main s => [.*]',
        'Main s :: (a,b) => s{a := b}', 'Main (#a #a) => a', "Main ('Main a) => a",
        'Main (a :: b c) => b', 'Main x =>', 'Main x => ()\nBad x', 'Main () => "a\rb"',
    ]:
        compile_source(source, reject=True)
    print('PASS native Core grouping, splicing, calls, edits, 36 comma equivalences, 18 invalid forms')


def slots():
    rules = '\n'.join(sample('Slots').splitlines()[2:])
    for mask in map(''.join, product('.*', repeat=4)):
        data = b'abcd'
        new = b'ZYXW'[:mask.count('*')]
        remaining = iter(new)
        old = bytes(x for x, mark in zip(data, mask) if mark == '*')
        changed = bytes(next(remaining) if mark == '*' else x for x, mark in zip(data, mask))
        values = '(' + ','.join(map(str, new)) + ')'
        expr = f'Fill(({mask}),xs,{values})'
        source = f'Main xs => Check Gather(({mask}),xs) {expr} Gather(({mask}),{expr})\n'
        source += 'Check a b c => (a b c)\n' + sample('Join') + rules
        check(source, data, old + changed + new)
    print('PASS all 16 four-slot masks, extraction, replacement and preservation')


if __name__ == '__main__':
    structure()
    slots()

from itertools import product
from pathlib import Path
from core_helpers import check, compile_source


def sample(name):
    return Path('examples', name + '.vt').read_text()


def structure():
    for name, data, expected in [
        ('Pieces', b'', b'OK\n'), ('Splice', b'abcd', b'cdab'),
        ('Swap', b'ab', b'ba'), ('Slots', b'abcd', b'adXbcY'),
    ]:
        check(sample(name), data, expected)
    check('Main ~ => Bytes ("","A","//")\nBytes (~,((*.....*.)),((****.*..),(****.*..))) => (65)', b'', b'A')
    check('Main ((x) xs) => (x)', b'a', b'a')
    check('Main ((x) xs) => xs', b'a', b'')
    check('Main ~ => Head ((65,66),67)\nHead ((x) xs) => x', b'', b'AB')
    check('Main ~ => Copy (*.,.*)\nCopy ((*.),(.*)) => (65)', b'', b'A')
    check('Main ~ => (65,66)', b'', b'AB')
    check('(65,66) <= Main ~', b'', b'AB')
    check('Main ~ => Same (65,65)\nSame (left :: #v,#v) => (v,left)', b'', b'AA')
    check('Main ((a) (b)) => ((b) (a))', b'ab', b'ba')
    check('Main (x) => (x)\nMain x => (66)', b'ab', b'B')
    check('Main (x,y) => Pick ((x,y))\nPick (x,y) => ~\nPick ((x,y)) => (y,x)', b'ab', b'ba')
    check('Main ~ => Both ((65),(66))\nBoth (a,b) => Join (a,b)\n' + sample('Join'), b'', b'AB')
    check('Main ~ => Piece((65,66),(66))\nPiece ((a : rest :: #t),#t) => ((a) rest)', b'', b'AB')
    check('Main ~ => Piece (*..)\nPiece (* xs) => Rest xs\nRest (..) => (65)', b'', b'A')
    for source in [
        'Main (x xs) => x', 'Main (x : y : xs) => x', 'Main x := y', 'Main s = (a,b) => a',
        'Main (x,,y) => y', 'Main (x,) => x', 'Main (x,y] => x', 'Main (x,y => x',
        'Main s[8] :: [a b] => s', 'Main s@8 => s', 'Main s => [.*]',
        'Main s :: (a,b) => s{a := b}', 'Main (#a #a) => a', "Main (?Main a) => a",
        'Main (a :: b c) => b', 'Main x =>', 'Main x => ~\nBad x', 'Main ~ => "a\rb"',
    ]:
        compile_source(source, reject=True)
    print('PASS native Core grouping, splicing, calls, edits, 18 invalid forms')


def slots():
    rules = '\n'.join(sample('Slots').splitlines()[2:])
    for mask in map(''.join, product('.*', repeat=4)):
        data = b'abcd'
        new = b'ZYXW'[:mask.count('*')]
        remaining = iter(new)
        old = bytes(x for x, mark in zip(data, mask) if mark == '*')
        changed = bytes(next(remaining) if mark == '*' else x for x, mark in zip(data, mask))
        values = '(' + ','.join(map(str, new)) + ')' if new else '~'
        expr = f'Fill(({mask}),xs,{values})'
        source = f'Main xs => Check (Gather(({mask}),xs),{expr},Gather(({mask}),{expr}))\n'
        source += 'Check (a,b,c) => Join (a,Join(b,c))\n' + sample('Join') + rules
        check(source, data, old + changed + new)
    print('PASS all 16 four-slot masks, extraction, replacement and preservation')


if __name__ == '__main__':
    structure()
    slots()

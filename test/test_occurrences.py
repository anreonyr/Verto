"""Same source extent and key offset. Only the neighbouring tokens change."""
from core_helpers import check, compile_source
from support import execute, target


def observe(source, expected):
    check(source, b'', bytes(expected))
    decimal = execute(target('interpret'), source.encode())
    assert list(map(int, decimal.splitlines())) == expected, (source, decimal)


def positions(prefix, items, rules):
    data = prefix + '(F,' + items + ')' + rules
    active = prefix + ' F(' + items + ')' + rules
    assert len(data) == len(active)
    assert data.index('F') == active.index('F')
    assert data.index(items) == active.index(items)
    return data, active


rules = '\nF (x,y) => (7,x,y)\nRead (?F,x,y) => (1)\nRead (7,x,y) => (2)\n'
data, active = positions('Main () => Read ', '41,42', rules)
observe(data, [1])
observe(active, [2])
assert compile_source(data) == compile_source('Main () => Read (F : (41,42))' + rules)
assert compile_source(data) != compile_source(active)
observe('Main () => Read Identity (F,41,42)' + rules + 'Identity x => x\n', [1])
observe('Main () => Edit (41,42)\nEdit s :: (x,y) => Id s{x => Id y,y => x}\nId x => x\n', [42,41])
observe('Main () => (\n    Id Id 1\n    Id 2\n)\nId x => x\n', [1,2])
compile_source('Main () => Take 1\nTake x => x 2', reject=True)

layout = '\nF (x,y) => (.,x,y)\nChoose (?F,x,y) => *\nChoose (.,x,y) => .\n'
data, active = positions('Read s[8] => Choose ', '.,*', layout)
mixed = target('mixed')
one = execute(mixed, b'Read s[8] => *\n')
zero = execute(mixed, b'Read s[8] => .\n')
assert one != zero
assert execute(mixed, data.encode()) == one
assert execute(mixed, active.encode()) == zero
print('PASS source occurrence, explicit tail, returned data, update, vertical items and Layout')

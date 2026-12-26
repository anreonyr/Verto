"""An invalid prefix must fail while reading, even in an unused clause."""
from core_helpers import check, compile_source
from support import execute, target

for prefix in ('x', '7', '.', '(7)'):
    source = 'Main () => (1)\nUnused x => ' + prefix + ' 2'
    compile_source(source, reject=True)
    execute(target('interpret'), (source + '\n').encode(), reject=True)

mixed = target('mixed')
execute(mixed, b'Read s[8] => *\nUnused () => . 1\n', reject=True)

# A symbol remains data as a sibling. A later replacement must not
# reinterpret the value even when its head has a matching definition.
source = ('Main () => (See Echo (F,41),See Echo F (41))\n'
          'Echo x => x\nF (x) => (7,x)\nSee (?F,x) => x\nSee (7,x) => 42')
check(source, b'', bytes([41, 42]))
assert execute(target('interpret'), (source + '\n').encode()) == b'41\n42\n'

# No new punctuation is reserved by the shared grammar.
check('Main () => |> 3\n|> x => (x)', b'', bytes([3]))
print('PASS unused prefixes, unchanged data and ordinary symbolic names')

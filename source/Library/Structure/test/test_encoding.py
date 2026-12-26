"""Compare spelling representations under the actual Form matcher and RV64I."""
from pathlib import Path
import re
from subprocess import run
from tempfile import TemporaryDirectory
import sys

from support import ROOT, RUN, execute, target

sys.path.append(str(ROOT / 'source/Language/Layout/test'))
from check_cpu import run_case


def check(label, rules, expected):
    # The interpreter prints decimal bytes. The native program emits raw bytes.
    source = rules.encode()
    interpreted = execute(target('interpret'), source)
    assert bytes(map(int, interpreted.splitlines())) == expected, (label, interpreted)
    image = execute(target('core'), b'\n' + source)
    with TemporaryDirectory() as folder:
        path = Path(folder) / 'lookup.elf'
        path.write_bytes(image)
        p = run([RUN, path], input=b'', capture_output=True, check=True, timeout=60)
        assert p.stdout == expected, (label, p.stdout)
    # Report the cost of this small program, without freezing compiler choices.
    counts = re.findall(rb'\b(?:steps|heap)=\d+', p.stderr)
    print(label, expected, 'ELF', len(image), *[c.decode() for c in counts])


# Two genuine rule heads. The table stores references to them. Resolve starts
# only after a name lookup. Reversing the table exposes a first-match collision.
queries = [f'Find ({key} ~,{order} ~)' for order in ('Forward', 'Backward')
           for key in ('Left', 'Right')]
program = """
Forward ~ => ((Left ~,X1c),(Right ~,Xq1))
Backward ~ => ((Right ~,Xq1),(Left ~,X1c))
Find (name,table) => Resolve (Lookup(name,table),X1c,Xq1)
Resolve
    (#k,#k,_) => X1c ~
    (#k,_,#k) => Xq1 ~
    (_,_,_) => 0
X1c ~ => 65
Xq1 ~ => 66
"""

flat = """
Lookup
    (#k,((#k,ref) : _)) => ref
    (name,(_ : rest)) => Lookup (name,rest)
    (_,~) => ~
"""

per_byte = """
Lookup
    (name,((key,ref) : rest)) => Select (Equal(name,key),ref,name,rest)
    (_,~) => ~
Equal
    (~,~) => *
    ((#x : xs),(#x : ys)) => Equal (xs,ys)
    (_,_) => .
Select
    (*,ref,_,_) => ref
    (.,_,name,rest) => Lookup (name,rest)
"""


def shortest(n):
    return ''.join('.*'[n >> i & 1] for i in range(n.bit_length()))


def row(items):
    return '(' + ','.join(items) + ')'


def grouped(name):
    return row('(' + shortest(c) + ')' for c in name)


names = (b'X1c', b'Xq1')
atoms = [row(map(str, s)) for s in names]
bits = [grouped(s) for s in names]
joined = ['(' + ''.join(map(shortest, s)) + ')' for s in names]
fixed = ['"' + s.decode() + '"' for s in names]
assert joined[0] == joined[1] and bits[0] != bits[1]
for label, spellings, lookup, expected in [
        ('byte atoms', atoms, flat, b'ABAB'),
        ('shortest flattened', joined, flat, b'AABB'),
        ('shortest grouped, whole Form', bits, flat, b'AABB'),
        ('shortest grouped, per byte', bits, per_byte, b'ABAB'),
        ('eight bits per byte', fixed, flat, b'ABAB')]:
    left, right = spellings
    keys = f'Left ~ => {left}\nRight ~ => {right}\n'
    common = program + keys + lookup
    check(label, 'Main ~ => ' + row(queries) + common, expected)
    for query, value in zip(queries, expected):
        # Layout returns a single RV64I result. Neither input may be written.
        run_case('Read s[8] => i32 ' + query + common, [0, 255],
                 result=lambda _: value, writes=lambda _: [])

# Applying the same lossy projection to numeric values changes observable
# matches. In particular, 1 and 9 happen to concatenate to the low bits of 19.
comparisons = """
Main ~ => (
    Same(09,9)
    Same(0,~)
    Same(19,(1,9))
    Same(65,"A")
    Same(X1c,"X1c")
    Pair 19
    Pair X1c
    Same(Leading ~,Nine ~)
    Same(Zero ~,~)
    Same(Nineteen ~,(One ~,Nine ~))
    Same((*.....*.),"A")
    Same(Spelling ~,"X1c")
    Pair Nineteen ~
    Pair Spelling ~
)
Same
    (#x,#x) => 1
    (_,_) => 0
Pair
    (_ : _) => 1
    _ => 0
X1c ~ => 65
Spelling ~ => ((...**.*.),(*...**..),(**...**.))
"""
for name, text in [('Leading', '09'), ('Nine', '9'), ('Zero', '0'), ('Nineteen', '19'), ('One', '1')]:
    bits = shortest(int(text))
    value = f'({bits})' if bits else '~'
    comparisons += f'{name} ~ => {value}\n'
check('atoms and candidate encodings', comparisons, bytes(7) + bytes([1])*7)

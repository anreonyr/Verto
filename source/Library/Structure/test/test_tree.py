"""Run all ordered pure Bit trees with at most four pairs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from support import execute, target
from trees import trees, compile_probe

# Shape takes the raw tree. Form and Length match (tree). Native projects the raw tree directly.
probe = """
Run
    ~ => ~
    input => Inspect Tree input
Inspect (t,rest) => Fields (Shape t,Form(t),Length(t),Native t,Run rest)
Native #v => v
Fields (s,f,n,native,tail)
    => Show (s,Show(f,Show(n,Show(native,Show(Restore(s,f),tail)))))
"""


def row(t):
    bits = t.translate(None, b'+0')
    form = bits if len(bits) == 1 else b''.join(b'+' + bytes([x]) for x in bits) + b'0'
    return t.replace(b'*', b'.') + form + b'+.' * len(bits) + b'0' + form + b'+' + t + b'0'


with TemporaryDirectory() as tmp:
    image = compile_probe(tmp, 'Length Shape Form Restore', probe)
    all_trees = [t for n in range(5) for t in trees(n)]
    assert len(set(all_trees)) == len(all_trees) == 3873
    for i in range(0, len(all_trees), 100):
        chunk = all_trees[i:i+100]
        assert execute(image, b''.join(chunk)) == b''.join(map(row, chunk)), i

# Exercise exact exhaustion, empty slots, out-of-range cuts and improper tails.
cases = """
Main ~ => (
    First Split((.),(~,*,.))
    Last Split((..),(*,.))
    Empty Split((...),(*,.))
    Empty Split((*),(*,.))
    Empty Split((.),(* : .))
    Whole Split(~,(*,.))
    Whole Split((.),(*,.))
    Atom Restore(.,*)
    Empty Restore(.,(*))
    Empty Restore((. : .),*)
    Empty Restore(.,(.*))
    Empty Restore(*,*)
    Pair Restore((. : .),(*.))
    Pair Restore(Shape (* : .),Form((* : .)))
    Nil Restore(~,~)
)
First ((~),(*,.)) => 1
Last ((*,.),~) => 2
Empty ~ => 3
Whole (left,right) => Check Append(left,right)
Check (*,.) => 4
Atom (*) => 5
Pair ((* : .)) => 6
Nil (~) => 7
"""
program = (cases + Path('../source/Tree.vt').read_text()).encode()
wanted = bytes([1, 2, 3, 3, 3, 4, 4, 5, 3, 3, 3, 3, 6, 6, 7])
with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'cases'
    image.write_bytes(execute(target('core'), b'\n' + program))
    assert execute(image) == wanted
assert bytes(map(int, execute(target('interpret'), program).splitlines())) == wanted
print('PASS 3873 trees, ordinary and projected Form, exact restoration and list cuts')

# Check the actual intermediate children, too. Swapping twice alone
# would also accept an implementation that never moved either child.
swaps = """
Run
    ~ => ~
    input => WriteBoth Tree input
WriteBoth (t,rest) => Show (Swap t,Show(Swap Swap t,Run rest))
Swap (a : b) => (b : a)
"""
with TemporaryDirectory() as tmp:
    image = compile_probe(tmp, 'Append', swaps)
    pairs = [(b'+' + a + b, b'+' + b + a) for n in range(4)
             for i in range(n + 1) for a in trees(i) for b in trees(n-i)]
    assert len(pairs) == 3870
    for i in range(0, len(pairs), 100):
        group = pairs[i:i+100]
        payload = b''.join(x for x, _ in group)
        assert execute(image, payload) == b''.join(y + x for x, y in group)
print('PASS all 3870 non-leaf trees, swapped and restored with exact boundaries')

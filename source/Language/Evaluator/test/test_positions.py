"""Check the linker's positions and compare pure inputs without the evaluator."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from positions import emitted, linked, path, pure
from support import ROOT, execute, target


tags = [f'Tag{i}' for i in range(256)]
slots = linked(' '.join(tags), [*map(str, range(256)), *tags])
assert slots == list(range(512)), slots
# Declaration order does not allocate a slot. An unused head and a
# shadowed clause can both mention the 257th symbol without using it.
vocabulary = ' '.join(['Extra', *reversed(tags)]) + '\n'
body = 'Main _ => (' + ','.join(tags) + ',Tag0)\n'
unused = vocabulary + 'Dead ~ => Extra\n' + body + 'Main _ => Extra\n'
assert emitted(unused.encode()) == [*range(256, 512), 256]

# Only the image needs an available slot. A later label still has a PC.
def program(last):
    items = ','.join([*tags, last, 'End ~'])
    return (vocabulary + f'Main _ => ({items})\nEnd ~ => (65)\n').encode()


reuse, overflow = program('Tag0'), program('Extra')
assert emitted(reuse) == [*range(256, 512), 256, 65]
execute(target('core'), overflow, reject=True)
labels = execute(target('symbols'), reuse)
assert b'End' in labels and execute(target('symbols'), overflow) == labels
print('PASS first use, reuse after exhaustion and independent label measurement')

assert linked('', ['!Temp', 'Temp', '(!Temp,Temp)']) == [256, 256, 257, 257]
assert linked('X1c Xq1', ['X1c', 'Xq1', 'X1c']) == [256, 257, 256]
assert linked('', ['9', '09', '9', '256', '-0', '09']) == [9, 256, 9, 257, 258, 256]
invalid = ['00', '001', '010', '256', '259', '260', '300', '999', '1000', '-1']
assert linked('', invalid + invalid[::-1]) == [*range(256, 266), *range(265, 255, -1)]
assert linked('K P', ['K', 'P', 'K(P)', 'P(K)', '.', '*', '46', '42']) == [
    256, 257, 256, 257, 257, 256, 258, 259, 46, 42]
print('PASS linked bytes, declarations, spellings and rule tags')

# Repeated uses may be different cells. A byte and a symbol with the
# same offset must still differ through both machine continuations.
packed = ' '.join(tags) + '\nMain xs => Compare (xs,(' + ','.join(tags) + '))\n' + """
Compare
    (~,~) => ~
    ((x : xs),(y : ys)) => (Tests(Hold x,Hold x),Tests(Hold y,Hold y),Tests(x,y) : Compare(xs,ys))
Hold value => value
Tests (x,y) => Pairs (Exact((x,y),1,0),Leaves(x,y))
Exact
    row :: @(x,x) => 1
    _ => 0
Leaves
    (#x,#x) => 1
    _ => 0
Pairs
    (1,1) => 1
    (0,0) => 0
"""
with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'packed.elf'
    image.write_bytes(execute(target('core'), packed.encode()))
    assert execute(image, bytes(range(256))) == bytes([1, 1, 0]) * 256
print('PASS structural and Form comparisons in both banks')

# No evaluator or equality library in this image. Even a successful branch
# with a failing alternative must not enter that alternative.
probe = """
Main (0) => Same ((~,(Bomb ~ : Bomb ~)),Bomb ~,(65))
Main (1) => Same (((~ : Bomb ~),((~) : Bomb ~)),Bomb ~,(66))
Main (2) => Same (((~ : Bomb ~),(~ : ~)),(67),(68))
Main (3) => Same (((~ : (~)),(~ : (~))),(69),Bomb ~)
Main (4) => Same (((~ : ~),~),Bomb ~,(70))
Main (5) => Same ((~,~),Bomb ~,(71))
Main (6) => Same ((Bomb ~,~),(72),(73))
Main (7) => Same ((~,Bomb ~),(74),(75))
Main (8) => Same ((Bomb ~,Bomb ~),(76),(77))
Main (9) => Same (((~ : Bomb ~),~),Bomb ~,(78))
Main (10) => Same (((~ : Bomb ~),(~ : Bomb ~)),(79),(80))
Main (11) => Same (((~ : Bomb ~),((~) : ~)),(81),Bomb ~)
Main (12) => All (Terms ~,Terms ~)
Main (13) => Same (((~ : ((~) : Bomb ~)),(~ : (~ : Bomb ~))),Bomb ~,(82))
Main (14) => Check Paths ~
// Record the direction of the first difference without forcing either tail.
Main (15) => Evidence Difference (((~ : Bomb ~),((~) : Bomb ~)))
Main (16) => Evidence Difference ((((~) : Bomb ~),(~ : Bomb ~)))
Main (17) => Evidence Difference (((~ : ~),(~ : ~)))
Main (18) => Evidence Difference ((~,~),(~,(~)),(Bomb ~,Bomb ~))
Main (19) => Evidence Difference ((~,~),(~,(~)),(Bomb ~,Bomb ~) : Bomb ~)
// The untouched work still contains the exact next pair and its lazy tail.
Main (20) => Sibling Difference ((~,(~)),(65,66) : Bomb ~)
Sibling (_,(x,y) : _) => (x,y)
Evidence
    ((~,(~)),(_,_)) => (65)
    (((~),~),(_,_)) => (66)
    ~ => (67)
Bomb 0 => ~
All
    (~,_) => ~
    ((x : xs),terms) => Row (x,terms,All(xs,terms))
Row
    (_,~,next) => next
    (x,(y : ys),next) => (Same((x,y),1,0) : Row(x,ys,next))
Check
    ~ => ~
    (xs : rest) => (Same((xs,xs),1,0) : Changes(xs,xs,~,Check rest))
// Flip each position separately, keeping the rest of the path intact.
Changes
    (~,_,_,more) => more
    ((bit : xs),original,rev,more)
        => (Same((original,Back(rev,(Flip bit : xs))),1,0) : Changes(xs,original,(bit : rev),more))
Back
    (~,xs) => xs
    ((x : rev),xs) => Back (rev,(x : xs))
Flip
    ~ => (~)
    (~) => ~
"""

terms = ['~']
for _ in range(3):
    terms = ['~'] + [f'({x} : {y})' for x, y in product(terms, repeat=2)]
probe += 'Terms ~ => (' + ','.join(terms) + ')\n'
probe += 'Paths ~ => (' + ','.join(map(path, slots)) + ')\n'
expected = [
    b'A', b'B', None, b'E', b'F', None, None, None, None, b'N', None, None,
    bytes(x == y for x, y in product(terms, repeat=2)), b'R', (bytes([1]) + bytes(9)) * len(slots),
    b'A', b'B', b'C', b'A', None, b'AB',
]
core = (ROOT / 'source/Language/Core/source/Rewrite.vt').read_text()
with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'positions.elf'
    image.write_bytes(execute(target('core'), ('\n' + probe + pure + core).encode()))
    for i, want in enumerate(expected):
        result = execute(image, bytes([i]), reject=want is None)
        assert result == (want or b''), (i, result[:24])
print('PASS pure equality, ordered failures and every packed position')

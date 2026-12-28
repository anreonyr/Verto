"""Only an observed substring can block a replacement."""
from pathlib import Path
from tempfile import TemporaryDirectory

from core_helpers import compile_source
from support import execute, target


def observe(body, rules, expected, inputs=()):
    source = f'Main ~ => {body}\n{rules}\nFail 1 => 11\n'
    text = execute(target('interpret'), source.encode(), reject=expected is None)
    assert text == b''.join(b'%d\n' % n for n in expected or ()), (source, text)
    with TemporaryDirectory() as tmp:
        image = Path(tmp) / 'case.elf'
        image.write_bytes(compile_source(source))
        for data, want in [(b'', expected), *inputs]:
            out = execute(image, data, reject=want is None)
            assert out == (want or b''), (source, data, out)


observe('Discard Middle Inner 0', 'Inner 0 => 1\nMiddle 2 => 9\nDiscard _ => (3)', bytes([3]))
observe('Right ((Fail 0,8),7)', 'Right (_,x) => (x)', bytes([7]))
observe('Twice Fail 1', 'Twice x => (x,x)', bytes([11, 11]))

# A real mismatch retries. Failure of a demanded operation cannot retry.
pick = 'Pick 12 => (4)\nPick _ => (3)'
observe('Pick Fail 1', pick, bytes([3]))
observe('Pick Fail 0', pick, None)
observe('(65,Fail 0)', '', None)
observe('(65 : Fail 0)', '', None)
observe('Keep (65,Fail 0)', 'Keep (x,_) => (x)', b'A')

# A rejected head must not demand the tail. A shared call can return an
# atom whose payload lives elsewhere. Check it even after an equality test.
observe('~', '''Main (0) => (256 : Loop ~)
Main (1) => (65,(Loop ~) : Loop ~)
Main (2) => Twice Value 65
Main (3) => Twice Value 256
Main (4) => Twice Value 255
Loop x => Loop x
Value x => x
Twice x => Pick (x,x)
Pick (x :: #v,#v) => (x,x)''', b'', [(b'\0', None), (b'\1', None), (b'\2', b'AA'),
                            (b'\3', None), (b'\4', b'\xff\xff')])

# Only the input changes. Both selectors run against the very same ELF.
observe('Run 1', """Main (n) => Run n
Run n => Pick (n,Fail 0,7)
Pick (0,x,_) => (x)
Pick (1,_,y) => (y)""", bytes([7]), [(b'\x00', None), (b'\x01', bytes([7]))])

# Retaining the original child still tests its pattern. A mismatch
# skips the child, a demanded failure cannot fall through, and reading
# the adjacent edit must leave the unobserved field suspended.
edited = 'Pick s :: ((65,x),z) => First s{z => 67}\nPick _ => (68)\nFirst ((a,_),b) => (a,b)'
observe('Pick ((65,Fail 0),~)', edited, b'AC')
observe('Pick ((66,Fail 0),~)', edited, b'D')
observe('Pick ((Fail 0,66),~)', edited, None)
observe('Pick (((65)),66)', 'Pick (#a,b) => (a,b)', b'AB')

head = 'Head (n : _) => (n)\nKeep s :: (x,65 : xs) => s{x => 66}'
observe('Head Keep (9,65 : Fail 0)', head, b'B')
observe('Head Keep (9,Fail 0 : 0)', head, None)
observe('Head Keep (9,(65 : Fail 0) : ~)', head.replace('65 : xs', '#(65,66) : xs'), None)

# An empty replacement still consumes its target. The right edit
# reads the old left binding, regardless of the order of the two edits.
for changes in ('a => ~, c => a', 'c => a, a => ~'):
    patch = 'Patch s :: (p :: (a,b),c) => Out s{' + changes + '}'
    observe('Patch ((65,66),67)', patch + '\nOut ((~,b),c) => (b,c)', b'BA')

# Discovering a change must not demand the new value. Even a hit
# that replaces the entire left branch may leave its payload suspended.
patch = 'Patch s :: (p :: (a,b),c) => Out s{p => Fail 0, c => b}'
observe('Patch ((65,66),67)', patch + '\nOut (_,c) => (c)', b'B')
observe('Patch ((65,66),67)', patch + '\nOut (p,c) => (p,c)', None)

# The first consumer demands a pair even through a retained label.
via = 'Via x => Take Give x\nGive x => (x,66)\nTake s :: (a,66) => s\nTake _ => (88)'
observe('Via 65', via, b'AB')
observe('Via 65', via.replace('(a,66)', '(a,67)'), b'X')
right = 'Keep (x : 66) => (x : 66)\nEmit (x : y) => (x,y)'
observe('Emit Keep (65 : 66)', right, b'AB')
observe('Emit Keep (65 : 66)', right.replace('=> (x : 66)', '=> (x : 67)'), b'AC')

# A projected Form is built only if observed. Observing it requires its leaves.
observe('Test (7,8,Fail 0)', 'Test #_ => (7)', bytes([7]))
observe('Test (7,8,Fail 0)', 'Test #x => Drop x\nDrop _ => (7)', bytes([7]))
first = 'Test #x => First x\nFirst (a : _) => (a)'
observe('Test (7,8,Fail 1)', first, bytes([7]))
observe('Test (7,8,Fail 0)', first, None)
observe('Test ((7,8,Fail 0),~)', 'Test (#x,#x) => (7)\nTest _ => (0)', None)
# Repeated structural bindings compare only as far as the first difference.
# A nested comparison may itself call rules and use the comparison stack.
site = 'T (@x,@x) => (7)\nT _ => (8)\nId x => x'
observe('T (((1,2),~,~),((Id 1,2),~,~))', site, bytes([7]))
observe('T (((1,Fail 0),~,~),((Id 2,2),~,~))', site, bytes([8]))
observe('T (((1,Fail 0),~,~),((Id 1,2),~,~))', site, None)
cell = 'T ($x,$x) => (7)\nT _ => (8)\nCheck 1 => 1'
observe('T ((~,(Check 1,2,3),~),(~,(1,Check 1,3),~))', cell, bytes([8]))
print('PASS demand, failure, dynamic selection, projections and complete output')

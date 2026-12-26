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

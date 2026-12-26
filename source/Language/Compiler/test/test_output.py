"""Keep spelling display and byte output distinct. Validate before the first write."""
from pathlib import Path
from tempfile import TemporaryDirectory

from core_helpers import compile_source, execute
from support import target


def expect(image, data, want, label):
    result = execute(image, data)
    expected = (1, b'') if want is None else (0, want)
    assert (result.returncode, result.stdout) == expected, (
        label, data[:48], expected, result.returncode, result.stdout[:48], result.stderr[-200:])


# Reference relation in ordinary Verto. Run through Serialize, so the
# interpreter must compute the projection before displaying decimal lines.
projection = """Output ~ => ~
Output (x : xs) => (Byte x : Output xs)
""" + ''.join(f'Byte {n} => {n}\n' for n in range(256))


def check(body, display, output=None, rules='', inputs=(), before=''):
    source = f'{before}Main ~ => {body}\n{rules}\n'
    expect(target('interpret'), source.encode(), display, 'interpret')
    reference = f'{before}Main ~ => Output {body}\n{rules}\n{projection}'
    lines = None if output is None else b''.join(b'%d\n' % n for n in output)
    expect(target('interpret'), reference.encode(), lines, ('projection', body))
    with TemporaryDirectory() as tmp:
        image = Path(tmp) / 'output.elf'
        image.write_bytes(compile_source(source))
        expect(image, b'', output, body)
        for data, want in inputs:
            expect(image, data, want, rules)


check('~', b'', b'')
check('(65 : ~)', b'65\n', b'A')
alphabet = bytes(range(256))
check('(' + ','.join(map(str, alphabet)) + ')',
      b''.join(b'%d\n' % n for n in alphabet), alphabet)

# These all have displayable atom spellings. No address or numeric conversion
# can make them legal bytes, regardless of the order in the constant table.
for atom in ('007', '-1', '-0', '256', '.', '*'):
    check(f'(65,{atom})', f'65\n{atom}\n'.encode())
check('(65,Tag)', b'65\nTag\n', rules='Declare ~ => !Tag')
# A local declaration carries its internal Key, not the letters of its name.
# Leave the particular address encoding to the reader.
local = execute(target('interpret'), b'Main ~ => (65,!Tag)\n\n')
assert local.returncode == 0 and local.stdout.startswith(b'65\n')
assert local.stdout.endswith(b'\n') and local.stdout[3:-1] not in (b'', b'Tag')
check('(65,!Tag)', local.stdout)
check('(256,999)', b'256\n999\n')
check('(999,256)', b'999\n256\n')
check('(1,007)', b'1\n007\n')
check('(65,0,255)', b'65\n0\n255\n', b'A\x00\xff', before='Unused ~ => (999,256,007)\n')
check('(65,007)', b'65\n007\n', before='Unused ~ => (999,256)\n')

# A structural error or a demanded failure after a valid prefix must leave
# stdout empty, including when it occurs in the tail rather than at a head.
for body in ('65', '(~)', '(65,(66))', '(65 : 66)'):
    check(body, None)
check('(65,Fail 0)', None, rules='Fail 1 => 0')

# One ELF must handle valid and invalid results selected at run time.
check('(65)', b'65\n', b'A', rules="""
Fail 1 => 7
Main (0 : xs) => xs
Main (1 : xs) => (65,Tag : xs)
Main (2 : xs) => (65 : xs)
Main (3 : xs) => (65 : Fail 0)
Main (4 : xs) => (65,xs)
Main (5 : xs) => BadTail xs
BadTail ~ => 66
BadTail (x : xs) => (x : BadTail xs)
Declare ~ => !Tag
""", inputs=[(b'\x00' + alphabet, alphabet), (b'\x01Z', None),
             (b'\x02Z', b'AZ'), (b'\x03', None), (b'\x04Z', None),
             (b'\x05' + alphabet * 16, None)])
print('PASS atom spelling, exact bytes, complete output and runtime selection')

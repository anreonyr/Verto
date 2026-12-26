"""The ASCII source alphabet, quoted octets and numeric spellings have different boundaries."""
from support import ROOT, target
from compare_core import execute, inspect
import sys
from string import ascii_letters
sys.path.append(str(ROOT / 'source/Language/Layout/test'))
from check_cpu import run_case


def reject(source):
    execute(target('core'), b'\nMain () => ()\n' + source, reject=True)
    execute(target('interpret'), b'Main () => ()\n' + source, reject=True)
    execute(target('mixed'), b'Read s[8] => *\n' + source, reject=True)


# Single-byte names are an independent check of the source alphabet.
# Check legal declarations together, but isolate each expected failure.
names = (ascii_letters + '+-/%&<>^|~;\\').encode()
declarations = b''.join(b'Get%d () => !%c\n' % (i, c) for i, c in enumerate(names))
execute(target('core'), b'\nMain () => ()\n' + declarations)
execute(target('interpret'), b'Main () => ()\n' + declarations)
execute(target('mixed'), b'Read s[8] => *\n' + declarations)
for c in range(128):
    if c not in names:
        reject(b'Get () => !%c\n' % c)

# Decimal is a whole token, with its spelling still intact. Digits are
# legal continuations of a name. A rule application has a name at its head.
for digit in b'0123456789':
    first = bytes([digit])
    for raw in (first, b'-' + first, first + b'X'):
        reject(b'Get () => !' + raw)
        reject(b'Get ?' + raw + b' => ()')
        reject(b'Get () => ' + raw + b'(())')
    reject(b'Get () => ' + first + b'X')
for bad in (b'X\rY', b'X\x00Y', b'X\x1fY', b'X\x7fY', b'X\x80Y', b'X\xffY'):
    reject(b'Get () => !' + bad)
for bad in (b'\x80', b'\xff', b'\r', b'\n', b'\xc3\xa9'):
    reject(b'Get () => "' + bad + b'"')

# All single-line ASCII content, including controls, comment markers and
# punctuation. Test byte order and the high bit independently of the reader.
def bits(c):
    return ''.join('.*'[(c >> bit) & 1] for bit in range(8))


alphabet = [c for c in range(128) if c not in (10, 13, 34)]
for start in range(0, len(alphabet), 8):
    chars = alphabet[start:start+8]
    text = '"' + ''.join(map(chr, chars)) + '"'
    pattern = '(' + ','.join('(' + bits(c) + ')' for c in chars) + ')'
    inspect([('Matches ' + text, 1), ('Matches(' + text + ')', 0)],
            'Matches ' + pattern + ' => 1\nMatches _ => 0\n', target('interpret'))
    run_case('Read s[8] => ' + text + '\n', [0, 255],
             result=lambda _: int.from_bytes(bytes(chars), 'little'), writes=lambda _: [])


# A source atom, a byte, a character spelling and a declaration are different.
rules = """
Id () => !X09 // 非 ASCII 注释、"、!、? 和 // 都不进入源码
Hit ?X09 => 1
Hit _ => 0
Same (#x,#x) => 1
Same (_,_) => 0
""".replace('\n', '\r\n')
cases = [('Hit Id ()', 1), ('Hit "X09"', 0), ('Same(09,9)', 0),
         ('Same(-9,9)', 0), ('Same(-9,-9)', 1), ('Same(65,"A")', 0),
         ('Same("A",(*.....*.))', 1), ('Same("9",9)', 0),
         ('Same("//",(****.*..****.*..))', 1)]
inspect(cases, rules, target('interpret'))
for expression, expected in cases:
    run_case('Read s[8] => ' + expression + rules.replace('=> 1', '=> *').replace('=> 0', '=> .'),
             [0, 255], result=lambda _: expected)
print('PASS ASCII alphabet, all 125 quoted bytes, name boundaries and numeric tokens')

# An explicit local label selects the original field. Outside that argument
# the same digits are again literal data. Neither spelling declares a Key.
octet = 'Bit :: .\nBit :: *\nByte :: (Bit,Bit,Bit,Bit,Bit,Bit,Bit,Bit)\n'
samples = [0, 1, 44, 255, 256, 0x1234, 0xff00, 0xffff]
run_case(octet + 'Read s :: (44 :: Byte, 044 :: Byte) => s{44 => 044,044 => 44}',
         samples, edit=lambda n: ((n & 255) << 8) | (n >> 8))
run_case('Read s[8] :: [44[8]] => 44', range(256), result=lambda n: n, writes=lambda _: [])
run_case('Read s[8] :: [3,x[5]] => x', range(256), result=lambda n: n >> 3, writes=lambda _: [])
run_case('Read s[8] => i8 44', range(256), result=lambda _: 44, writes=lambda _: [])
print('PASS distinct numeric labels, width, padding, literal data and simultaneous writes')

# Header and body must use the same line boundary. Never join names
# across a carriage return or pass half a CRLF to the alphabet.
for reader in (target('core'), target('lift')):
    for row in (b'', b'Foo', b'Foo Bar'):
        source = row + b'\nMain () => (65)\n'
        assert execute(reader, source) == execute(reader, source.replace(b'\n', b'\r\n'))
    source = b'Foo\nMain () => Is Foo\nIs ?Foo => (65)\n'
    assert execute(reader, source) == execute(reader, source.replace(b'\n', b'\r\n'))
    execute(reader, b'F\roo\nMain () => (65)\n', reject=True)
print('PASS LF and CRLF external names and body in core and lift')

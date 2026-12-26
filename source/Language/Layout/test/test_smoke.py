"""Check reference machine code and representative layout transformations."""
from pathlib import Path
from hashlib import sha256
from functools import lru_cache
from support import ROOT, execute, target


def mixed(src):
    return execute(target('mixed'), src)


@lru_cache(None)
def example(name):
    return mixed(Path('examples', name + '.vt').read_bytes())


def reference(name):
    return Path('reference', name).read_bytes()


assert example('Third') == reference('get.bin')
assert example('Set') == reference('put.bin')
for a, b in [('Read', 'Renamed'), ('Flat4', 'Paired4'), ('Float', 'FlatFloat'),
             ('ReadNine', 'GetAcross')]:
    assert example(a) == example(b)
assert mixed(reference('Open.vt'))
execute(target('mixed'), reference('Width.vt'), reject=True)
assert mixed(reference('FloatConstant.vt')) == reference('FloatConstant.bin')

for spec in (b's[16] :: [a, x[9]@3, b]\n', b's[16] :: [[a] [x[9]@3] [b]]\n'):
    assert execute(target('map'), spec) == b's 0 16 8\na 0 3 8\nx 3 9 1\nb 12 4 4\n'
execute(target('mixed'), b'F s[16] :: [a, x[9 8]@3, b] => x\n', reject=True)

for name, before, after in [('SameThree', b'(*...),x', b'x,(*...)'),
                            ('SplitCommon', b'Use (((*.), (..)),x,(*...))', b'Use (x,(*...),((*.), (..)))')]:
    src = Path('examples', name + '.vt').read_bytes()
    changed = src.replace(before, after)
    assert src != changed and mixed(src) == mixed(changed)

value = mixed(b'F x[8] => (*.......)\n')
edit = mixed(b'F x[8] => x{x => (*.......)}\n')
assert value == mixed(b'F x[8] => Form (*.......)\nForm #v => v\n')
assert edit == mixed(b'F s[8] :: [x[8]] => s{x => (*.......)}\n') and edit != value
assert example('ProjectOffset') == bytes.fromhex('13 05 30 00 67 80 00 00')
assert example('ProjectSize') == bytes.fromhex('13 05 90 00 67 80 00 00')
print('PASS field reads and writes, width, recursive layout, Form and projections')

# Check the historical sample outputs even when a full replay was not requested.
baseline = (ROOT / 'test/proof/baseline.sha256').read_text().splitlines()
assert baseline
for row in baseline:
    digest, filename = row.split()
    name = Path(filename).stem
    assert sha256(example(name)).hexdigest() == digest, name
print('PASS', len(baseline), 'historical machine-code samples')

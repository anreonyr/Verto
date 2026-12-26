"""A second build must reproduce both the requests and the results."""
from support import BUILD, ROOT, execute

if not __debug__:
    raise RuntimeError('Assertions must be enabled')


def compare(name):
    assert (BUILD / name).read_bytes() == (BUILD / ('replay-' + name)).read_bytes(), name


compare('names')
compare('all.src')
names = (BUILD / 'names').read_text().split()
assert names and len(names) == len(set(names))
for goal in names:
    compare(goal + '.src')
    compare(goal + '.elf')

assert execute(BUILD / 'replay-audit.elf') == (ROOT / 'test/proof/catalog.bin').read_bytes()
out = BUILD / 'layout'
out.mkdir(exist_ok=True)
samples = sorted((ROOT / 'source/Language/Layout/test/examples').glob('*.vt'))
assert samples
for f in samples:
    source = f.read_bytes()
    result = execute(BUILD / 'mixed.elf', source)
    assert result == execute(BUILD / 'replay-mixed.elf', source), f
    (out / (f.stem + '.bin')).write_bytes(result)
print('PASS generation 3 reproduced', len(names), 'targets, their inputs and', len(samples), 'examples')

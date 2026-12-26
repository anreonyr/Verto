"""A second build must reproduce both the requests and the results."""
from support import BUILD, ROOT, execute
from transcript import inputs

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


# The two transcripts could agree even if both reused a stale generated
# fragment. Apply the third generation's standalone generators to the
# recorded source bytes in the order specified by each consumer.
def generated(goal, generator, fragment, *keys):
    files = inputs(BUILD / f'replay-{goal}.src')
    request = b''.join(files[key] for key in keys)
    output = execute(BUILD / f'replay-{generator}.elf', request)
    assert output == files[f'@/{goal}/{fragment}'], (goal, fragment)


for goal in ('audit', 'search', 'pairs', 'final'):
    generated(goal, 'lift', 'Choice/Catalog.vt', 'RV64I/Choice/symbols',
              'Language/Compiler/Machine/ISA.vt', 'RV64I/Choice/Sub.vt')
for goal in ('map', 'mixed'):
    generated(goal, 'link', 'Layout/Library.vt', 'Language/Layout/Library/Binary32.vt')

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
print('PASS generation 3 reproduced', len(names), 'targets, their inputs, 6 generated fragments and', len(samples), 'examples')

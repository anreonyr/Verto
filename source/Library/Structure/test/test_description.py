"""Prefix description + payload, compared to a separate representation."""
from itertools import product
from tempfile import TemporaryDirectory
from support import execute
from trees import trees, compile_probe

probe = """
Run
    () => ()
    input => Result Input input
Input
    (48 : rest) => Prepend (.,Input rest)
    (49 : rest) => Prepend (*,Input rest)
    (10 : rest) => ((),rest)
Prepend (bit,(word,tail)) => ((bit : word),tail)
Result (word,rest) => Report (Decode(word),Run rest)
Report
    ((),tail) => (10 : tail)
    ((tree),tail) => Show (tree,Output(Encode(tree),tail))
Output
    ((),tail) => (10 : tail)
    ((. : bits),tail) => (48 : Output(bits,tail))
    ((* : bits),tail) => (49 : Output(bits,tail))
"""


def describe(tree):
    tags = {ord('0'): b'0', ord('+'): b'11', ord('.'): b'10', ord('*'): b'10'}
    return b''.join(tags[node] for node in tree) + tree.translate(None, b'0+').translate(
        bytes.maketrans(b'.*', b'01'))


records = {describe(t): t for n in range(5) for t in trees(n)}
assert len(records) == 3873
# A shape with k pairs takes at least 3*k+1 bits. No k>4 fits in 12.
short = {bytes(bits) for n in range(13) for bits in product(b'01', repeat=n)}
samples = sorted(short | records.keys())
with TemporaryDirectory() as tmp:
    image = compile_probe(tmp, 'Encode Decode', probe)
    for i in range(0, len(samples), 100):
        chunk = samples[i:i+100]
        raw = b''.join(bits + b'\n' for bits in chunk)
        expected = b''.join(records[bits] + bits + b'\n' if bits in records else b'\n'
                            for bits in chunk)
        assert execute(image, raw) == expected, i

print('PASS', len(records), 'unique descriptions and all', len(short), 'inputs up to 12 Bits')

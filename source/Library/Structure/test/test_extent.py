"""Check a byte count on input, then enumerate self-inclusive header sizes."""
from pathlib import Path
from tempfile import TemporaryDirectory

from support import execute, target
from trees import compile_probe

# Construct a proper list of octets. Use a nonzero last bit in the body.
probe = """
Run
    (0 : bytes) => Counts Lengths(Body(bytes))
    (1 : bytes) => Flag CheckExtent(Body(bytes))
    (2 : bytes) => Flag CheckExtent(((........) : Body(bytes)))
    (3 : bytes) => Flag CheckExtent(((********) : Body(bytes)))
Body
    () => ()
    (_ : more) => ((.......*) : Body(more))
Counts
    () => ()
    (marks : rest) => Dots marks Counts(rest)
Dots
    () tail => (10 : tail)
    (. : marks) tail => (46 : Dots(marks,tail))
Flag . => (0)
Flag * => (1)
"""

with TemporaryDirectory() as tmp:
    image = compile_probe(tmp, 'CheckExtent Lengths', probe)

    def totals(size):
        return [len(line) for line in execute(image, b'\x00' + bytes(size)).splitlines()]

    for m in [*range(130), 253, 254, 255, 256, 16380, 16381, 16382, 16383]:
        expected = [m + k for k in range(1, 5) if ((m + k).bit_length() + 6) // 7 == k]
        assert totals(m) == expected, m
    assert totals(126) == [127, 128]
    assert totals(16381) == [16383, 16384]
    assert execute(image, bytes([1])) == bytes([0])
    assert execute(image, bytes([3]) + bytes(254)) == bytes([1])
    assert execute(image, bytes([2]) + bytes(255)) == bytes([0])

cases = """
Main () => (
    Flag(CheckExtent(((**......), (*...*...), (.*...*..))))
    Flag(CheckExtent(((.*......), (*...*...), (.*...*..))))
    Flag(CheckExtent(((*.......))))
    Flag(CheckExtent(((*.......), (........))))
    Flag(CheckExtent(((.*......), ())))
    Flag(CheckExtent(((.*......), (........*))))
    Flag(CheckExtent(((.*......), (.,.,.,.,.,.,.,()))))
    Empty(Lengths(((*..))))
)
Flag . => 0
Flag * => 1
Empty () => 0
"""
source = (cases + Path('../source/Tree.vt').read_text() + Path('../source/Extent.vt').read_text()).encode()
expected = bytes([1, 0, 1, 0, 0, 0, 0, 0])
with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'fixed'
    image.write_bytes(execute(target('core'), b'\n' + source))
    assert execute(image) == expected
assert bytes(map(int, execute(target('interpret'), source).splitlines())) == expected
print('PASS fixed-width length validation and variable-width self-inclusive candidates')

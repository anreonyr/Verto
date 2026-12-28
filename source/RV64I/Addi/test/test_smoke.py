from pathlib import Path
from support import target, execute

for name in ('Plus.vt', 'Nested.vt', 'Direct.txt'):
    assert execute(target('addi'), Path('examples', name).read_bytes()) == bytes.fromhex('93 02 83 00')
print('PASS Addi spelling and encoding')

# The state can be kept whole, by suffix or via another spelling of a field.
assert execute(target('addi'), b'F r :: (x5,x6) => r') == b''
assert execute(target('addi'), b'F r :: (x5,x6,x7) => r{x5 => Add (x6,8)}') == bytes.fromhex('93 02 83 00')
assert execute(target('addi'), b'F (x5,a :: x6) => (Add(a,8),x6)') == bytes.fromhex('93 02 83 00')
execute(target('addi'), b'F r :: (x5,65) => r', reject=True)

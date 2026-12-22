from pathlib import Path
from support import target, execute

for name in ('Plus.vt', 'Nested.vt', 'Direct.txt'):
    assert execute(target('addi'), Path('examples', name).read_bytes()) == bytes.fromhex('93 02 83 00')
print('PASS Addi spelling and encoding')

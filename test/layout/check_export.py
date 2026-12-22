"""The same library works as local ordinary rules, and under a new name."""
from pathlib import Path
from check_cpu import code, ex
import subprocess
library=Path('../../source/Layout/Binary32.vt').read_text()
assert library.startswith('f32 ')
renamed=library.replace('f32 ','TestFloat ',1)
source=Path('examples/LiteralForms.vt').read_text()
original=ex('LiteralForms')
assert code(source.replace('f32 ','TestFloat ')+'\n'+renamed)==original
print('PASS TestFloat as ordinary user clauses, identical',len(original),'bytes')
# Any other identifier works too. A different argument must produce a
# different result. A tiny user definition can replace the bundled rule.
one=source.replace('f32 "3.33333"','(.......................*******..)')
assert code(source.replace('f32 "3.33333"','TestFloat "1"')+'\n'+renamed)==code(one)!=original
assert code(source+'\nf32 _ => (.......................*******..)\n')==code(one)
print('PASS second input, local precedence and literal output')
# Exercise the export mechanism with an unrelated rule and a list literal.
out=subprocess.run(['../../build/run','../../build/link.elf'],input=b'Invert . => *\nInvert * => .\n',capture_output=True,check=True).stdout
assert b'Box Invert(Unbox(arg))' in out and b'f32' not in out and b'Invert . => *' in out
print('PASS export derives name from source')
# Construct exactly the same bytes from compact bit tuples. No string token,
# host float conversion, or runtime load is required.
argument='('+', '.join('('+format(x,'08b')[::-1].translate(str.maketrans('01','.*'))+')' for x in b'3.33333')+')'
assert code(source.replace('f32 "3.33333"','f32 '+argument))==original
assert code(source.replace('f32 "3.33333"','f32 Drop("X3.33333")')+'\nDrop ((_) xs) => xs\n')==original
code(source.replace('f32 "3.33333"','f32 text'),True)
print('PASS same ASCII bytes via bit literals and a computed suffix; open Cell refused')

"""The same library works as local ordinary rules, and under a new name."""
from pathlib import Path
from check_cpu import code, ex
from support import target, execute
from notation import check_notation
from transcript import inputs
library=Path('../source/Library/Binary32.vt').read_text()
body = library.encode()
wrapper = b"Library ((102,51,50),arg) => Box (f32 Unbox(arg))\n"
assert body.startswith(b'f32 ') and b'"0123456789"' in body
generated = inputs(target('mixed').with_suffix('.src'))['@/mixed/Layout/Library.vt']
check_notation('Library.vt', generated)
assert generated == wrapper + body
assert execute(target('link'), body) == generated
print('PASS native export clause and verbatim library body')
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
# Construct exactly the same bytes from compact bit tuples. No string token,
# host float conversion, or runtime load is required.
argument='('+', '.join('('+format(x,'08b')[::-1].translate(str.maketrans('01','.*'))+')' for x in b'3.33333')+')'
assert code(source.replace('f32 "3.33333"','f32 '+argument))==original
assert code(source.replace('f32 "3.33333"','f32 Drop "X3.33333"')+'\nDrop ((_) xs) => xs\n')==original
code(source.replace('f32 "3.33333"','f32 text'),True)
print('PASS same ASCII bytes via bit literals and a computed suffix; open Cell refused')

"""The generated wrapper must follow the first rule's spelling."""
from support import target, execute

out = execute(target('link'), b'Invert . => *\nInvert * => .\n')
assert b'Box (Invert Unbox(arg))' in out and b'f32' not in out and b'Invert . => *' in out
print('PASS export derives name from source')

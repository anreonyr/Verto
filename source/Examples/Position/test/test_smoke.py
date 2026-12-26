from pathlib import Path
from support import execute, target

image = target('position')
assert execute(image, b'AAB') == b'BA'
execute(image, b'ACB', reject=True)
source = Path('../source/Main.vt').read_bytes()
bad = source.replace(b'left => y', b'x => y')
assert bad != source
execute(target('core'), b'\n' + bad, reject=True)
print('PASS equal content, distinct positions, invalid edit target refused')

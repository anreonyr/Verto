from support import ROOT, execute, target
from transcript import inputs

image = target('reverse')
reverse = image.with_suffix('.src')
assert list(inputs(reverse)) == ['Examples/Reverse/Project.vt', 'Library/Sequence/Project.vt',
                                 'Library/Sequence/Operations.vt', 'Examples/Reverse/Main.vt']
assert execute(image, b'abcd') == b'dcba'
assert execute(ROOT / 'tool/seed.elf', reverse.read_bytes()) == b'\0' + image.read_bytes()
print('PASS isolated discovery and direct transcript replay')

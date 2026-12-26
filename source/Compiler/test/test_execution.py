"""Exercise the ABI with real frames, binary input and match failures."""
from pathlib import Path
from tempfile import TemporaryDirectory
from support import target, execute


def compiled(source, data=b'', reject=False):
    with TemporaryDirectory() as tmp:
        image = Path(tmp) / 'program.elf'
        image.write_bytes(execute(target('core'), source))
        return execute(image, data, reject=reject)


def sample(name):
    return Path('examples', name).read_bytes()


frames = b' '.join(sample('protocol.names').split()) + b'\n' + sample('frames.vt') + sample('check.vt')
assert compiled(frames) == b'Accepted\nStillInUse 41\n'
assert compiled(frames.replace(b'(A,Fail,41)', b'(A,Fail,99)', 1)) == b'WrongTicket 41\n'
assert compiled(sample('echo.vt'), b'abc\0\xff') == b'\xff\0cba'
assert compiled(b'\nMain input => (65,10)\n') == b'A\n'
compiled(b'\nMain (0) => ()\n', reject=True)
assert compiled(sample('bits.vt')) == b'ABCDEFGG'
for bad in ('[10]', '[]', '[*]', '[.', '*]'):
    execute(target('core'), f'\nMain () => {bad}\n'.encode(), reject=True)
print('PASS frames, mutated ticket, binary echo, constant, bits and invalid groups')

with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'stream.elf'
    image.write_bytes(execute(target('core'), b'\n' + sample('Stream.vt')))
    for data in (b'', b'\x00', b'\xff', bytes(range(256)), bytes(range(256))*256):
        assert execute(image, data) == data, len(data)
print('PASS runtime Form comparison and projection up to 65536 bytes')

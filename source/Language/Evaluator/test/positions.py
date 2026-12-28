"""Read the ordered literal loads of one straight-line product."""
from pathlib import Path
from struct import iter_unpack, unpack_from

from support import execute, target


pure = Path(__file__).with_name('Pure.vt').read_text()
packed = Path(__file__).with_name('Packed.vt').read_text()


def linked(vocabulary, items):
    source = f"{vocabulary}\nMain _ => ({','.join(items)})\n"
    return emitted(source.encode())


def emitted(request):
    image = execute(target('core'), request)
    # Instructions have a nonzero opcode. Code addresses precede the RW
    # segment. Only aligned literal payloads point into these two pages.
    entry, headers = unpack_from('<QQ', image, 24)
    base, = unpack_from('<Q', image, headers + 16)
    slots = [(word - 0x3000000) >> 8 for word, in iter_unpack('<Q', image[entry - base:])
             if 0x3000000 <= word < 0x3020000 and not word & 255]
    return slots


def path(slot):
    return '(' + ','.join('(~)' if bit == '1' else '~' for bit in f'{slot:09b}') + ')'


def adapter():
    # External input only. No comparison in Pure needs a packed atom.
    tags = 'K V P C Label Anon Hash Hit Absent Ask'
    items = ['0', '1', '2', '3', '9', '65', '66', *tags.split()]
    slots = linked(tags, items)
    assert len(items) == len(set(slots)) == len(slots)
    return ''.join(f'Position {"?" if key.isalpha() else ""}{key} => {path(slot)}\n'
                   for key, slot in zip(items, slots))

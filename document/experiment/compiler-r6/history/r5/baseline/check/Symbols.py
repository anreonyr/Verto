"""Recover the exact program labels in an already built compiler.

Compile a temporary copy of the linker with an additional output suffix.
This does not edit the measured compiler or its input. Reject a trace if
the ordinary ELF prefix differs at even one offset. To use the result,
select the last decimal pc not greater than an absolute guest address.
Coalesced blocks have one row and all aliases. Raw labels preserve the
failure suffix and loop distinctions omitted from the rule column.

python3 check/Symbols.py > symbols.tsv
python3 check/Symbols.py --source ../v14/Verto.vt --image check/Head.elf
"""
import argparse
from collections import defaultdict
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def probe(source):
    # Only the flat byte spellings of self-compiler labels are used here.
    # They admit ASCII, row prefix 255 and private prefix 254, never 252.
    # Every address precedes its label and occupies exactly eight bytes.
    boundary = b'Image (entry, kit, runtime, (pc, labels, rev))'
    if source.count(boundary) != 1 or b'ProbeBuckets' in source or b'ProbeRows' in source:
        raise ValueError('unexpected linker spelling or a probe name conflict')
    start = source.index(b'=>', source.index(boundary)) + 2
    end = source.index(b'\n\n', start)
    expr = source[start:end].strip()
    return (source[:start] + b' Append (' + expr +
            b', ProbeBuckets labels)' + source[end:] + b"""

ProbeBuckets
    ~ => ~
    ((_, rows) : rest) => ProbeRows (rows, ProbeBuckets rest)

ProbeRows
    (~, tail) => tail
    (((key, (address, _)) : rest), tail) => Splice (address, Append(key, (252 : ProbeRows(rest, tail))))
""")


def display(key):
    if key.startswith(b'\xfe\xfe'):
        key = key[2:]
    elif key.startswith(b'\xfe'):
        if key == b'\xfe\x09':
            return '@Indirect'
        if len(key) in (2, 3) and 1 <= key[1] <= 8:
            return '@Projection'
        raise ValueError('unknown private entry ' + key.hex())
    name = key.lstrip(b'\xff').decode('ascii')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9]*', name):
        raise ValueError('unknown source entry ' + key.hex())
    return name


def decode(image, stream):
    if not stream.startswith(image):
        raise ValueError('label-producing compiler changed the guest image')
    base = int.from_bytes(image[80:88], 'little')
    main = int.from_bytes(image[192:200], 'little')
    rows = defaultdict(list)
    names = set()
    i = len(image)
    while i < len(stream):
        pc = int.from_bytes(stream[i:i+8], 'little')
        i += 8
        end = stream.index(252, i)
        key = stream[i:end]
        if pc % 8 or not base < pc < base+len(image) or key in names:
            raise ValueError('invalid label table')
        rows[pc].append(key)
        names.add(key)
        i = end + 1
    if b'Main' not in rows[main]:
        raise ValueError('entry label does not match the ELF entry cell')
    lines = ['pc\trule\tlabels']
    for pc, keys in sorted(rows.items()):
        aliases = '|'.join(sorted({display(n) for n in keys}))
        raw = '|'.join(n.hex() for n in keys)
        lines.append(f'{pc}\t{aliases}\t{raw}')
    print('ELF sha256', hashlib.sha256(image).hexdigest(), 'labels',len(names),
          'distinct addresses',len(rows),'first',min(rows),file=sys.stderr)
    return '\n'.join(lines) + '\n'


def main():
    folder = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', type=Path, default=folder.parent/'Verto.vt')
    ap.add_argument('--image', type=Path, default=folder.parent/'Verto.elf')
    args = ap.parse_args()
    source = args.source.read_bytes()
    image = args.image.read_bytes()
    if image[:6] != b'\x7fELF\x02\x01' or int.from_bytes(image[96:104], 'little') != len(image):
        raise ValueError('expected a Verto RV64 ELF')
    with tempfile.TemporaryDirectory(prefix='verto-symbols-') as directory:
        temp = Path(directory)
        runner = temp/'guest'
        subprocess.run(['cc', '-O3', '-std=gnu11', '-Wall', '-Wextra', str(folder/'Guest.c'),
                        '-o', str(runner)], check=True)
        collector = temp/'collector.elf'
        compiler = subprocess.run([str(runner), str(args.image)], input=probe(source),
                                  stdout=subprocess.PIPE, check=True)
        collector.write_bytes(compiler.stdout)
        result = subprocess.run([str(runner), str(collector)], input=source,
                                stdout=subprocess.PIPE, check=True)
        sys.stdout.write(decode(image, result.stdout))


if __name__ == '__main__':
    main()

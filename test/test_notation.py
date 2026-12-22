"""Audit current source and examples without compiling unrelated targets."""
from notation import check_notation
from support import ROOT

check_notation('prefix', b'Offset @(_, n) => i32 n')
check_notation('coordinates', b'Locate @(10,3) => *')
check_notation('pinned', b'F x[9]@3 => x')
for old in (b'F x@(3 9) => x', b'F x@3 => x', b'F @(3 9) => x'):
    try:
        check_notation('obsolete', old)
    except AssertionError:
        continue
    raise AssertionError(old)

files = sorted(p for d in ('source', 'test') for p in (ROOT / d).rglob('*.vt'))
assert files
for p in files:
    check_notation(p, p.read_bytes())
assert not list(ROOT.rglob('*.vs'))
assert not (ROOT / 'syntax').exists()
makefile = (ROOT / 'Makefile').read_text()
assert not any(name in makefile for name in ['surface.elf', 'Surface.vt', 'bridge.elf'])
print('PASS source audit,', len(files), 'Verto sources and examples')

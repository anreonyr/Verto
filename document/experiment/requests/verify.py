"""Cross-check runtime probes and byte-level reproduction on the Verto runner."""
from pathlib import Path
from hashlib import sha256
import json,subprocess,sys
if not __debug__:raise RuntimeError('checks require assertions')
root=Path(sys.argv[1])
build=Path(sys.argv[2])
ref=Path(sys.argv[3])
report=Path(sys.argv[4])
r=json.loads((report/'observe.json').read_text())
assert len(r['rows'])==100
for key in ['before','after']:
    assert all(n==0 for k,n in r[key].items() if k!='programs')
assert all(p['before']['compile']['sha']==p['after']['compile']['sha'] for p in r['rows'])
print('PASS interpreter/native demand and equal ELF digests for 100 programs')
pairs=json.loads((report/'bench.json').read_text())
assert len(pairs)==24 and sum(len(row['runs']) for row in pairs[::2])==889
for old,new in zip(pairs[::2],pairs[1::2]):
    assert old['case']==new['case'] and old['sha']==new['sha'] and old['runs']==new['runs']
print('PASS 12 native programs, 889 input/output/exit/instruction/heap/stack records')
def output(image,src):
    return subprocess.check_output([root/'build/run',image],input=src,stderr=subprocess.DEVNULL,timeout=60)
examples=sorted((root/'source/Language/Layout/test/examples').glob('*.vt'))
assert len(examples)==75
sums={Path(row.split()[1]).stem:row.split()[0] for row in (root/'test/proof/programs.sha256').read_text().splitlines()}
for f in examples:
    b=output(build/'mixed.elf',f.read_bytes())
    assert sha256(b).hexdigest()==sums[f.stem], f
    assert b==output(ref/'mixed.elf',f.read_bytes())
assert output(build/'audit.elf',b'')==(root/'test/proof/catalog.bin').read_bytes()
print('PASS 75 Layout outputs against reference and proof digests, and catalog.bin')

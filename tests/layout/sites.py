"""Recover all historical calls from the executable operations of the V0 Image."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path('seed').resolve()))
from eval import read

rows = read('build/memory')[1]
boundary = next(i for i,r in enumerate(rows) if r[1] == 'gen')
sites = ['layer,clause,rule,pattern,operation']
for i,(_,name,p,code) in enumerate(rows):
    if name in ('word','reg','effect','scanner'):
        continue
    layer = 'frontend' if i < boundary else 'backend'
    for j,op in enumerate(code):
        if op == ('Invoke','cat',2):
            sites.append(f'{layer},{i+1},{name},{p[1]},{j}')
if len(sites) != 37 or len({s.split(',')[1] for s in sites[1:]}) != 31 or '\n'.join(sites)+'\n' != Path('document/verification/cat.csv').read_text():
    raise ValueError('V0 call graph changed')
print('Historical Image verified, 36 calls in 31 clauses')

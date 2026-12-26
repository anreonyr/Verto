from support import target
from transcript import inputs

for name, selected, omitted in [('map','Report','Compile'), ('mixed','Compile','Report')]:
    files = inputs(target(name).with_suffix('.src'))
    assert f'Language/Layout/{selected}.vt' in files and f'Language/Layout/{omitted}.vt' not in files
print('PASS selected Layout fragments')

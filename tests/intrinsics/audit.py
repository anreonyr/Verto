"""Exercise each V0 intrinsic using the Image produced by the seed front end."""
from collections import Counter
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path('seed').resolve()))
from eval import read

out = Path('build/intrinsics')
out.mkdir(exist_ok=True)
source = Path('build/self.pat').read_text(encoding='ascii')
seed = Path('seed/verto.elf')
qemu = sys.argv[1]
rules = read('build/memory')[1]
boundary = next(i for i, r in enumerate(rules) if r[1] == 'gen')
names = [p[1] for _, name, p, _ in rules if name == 'intrinsic']
if len(names) != 27 or len(set(names)) != len(names) or boundary != 61:
    raise ValueError('V0 intrinsic or frontend manifest changed')

def compile_with(exe, text, want=0):
    r = subprocess.run([qemu, str(exe)], input=text.encode('ascii'),
                       stdout=subprocess.PIPE, timeout=90)
    if r.returncode != want or (want and r.stdout) or (not want and not r.stdout.startswith(b'\x7fELF')):
        raise ValueError((exe, r.returncode, len(r.stdout)))
    return r.stdout

def executable(path, data):
    path.write_bytes(data)
    path.chmod(0o755)
    return path

def audit():
    sites = []
    counts = Counter()
    arities = {}
    for i, (_, name, p, body) in enumerate(rules):
        if name in ('word', 'reg', 'effect', 'scanner'):
            continue
        for j, op in enumerate(body):
            if op[0] != 'Invoke' or op[1] not in names:
                continue
            _, target, n = op
            if arities.setdefault(target, n) != n:
                raise ValueError((target, n))
            layer = 'frontend' if i < boundary else 'backend'
            counts[target, layer] += 1
            sites.append(f'{target},{layer},{i+1},{name},{p[0]},{j}')
    (out / 'sites.csv').write_text('name,layer,clause,rule,pattern,operation\n' +
                                   '\n'.join(sites) + '\n')
    print('name,arity,frontend,backend,without_rule,output_bytes')
    for name in names:
        mutant, hits = re.subn(r'(?m)^intrinsic = ' + name + r'\(\) => [^.]*\.\n', '', source)
        if hits != 1:
            raise ValueError((name, hits))
        # Generation one embeds the altered instruction selection. It is
        # generation two that actually tries to compile with a missing case.
        exe = executable(out / 'missing.elf', compile_with(seed, mutant))
        compile_with(exe, mutant, want=3)
        print(name, arities[name], counts[name, 'frontend'], counts[name, 'backend'],
              3, 0, sep=',', flush=True)
    (out / 'missing.elf').unlink()

if __name__ == '__main__':
    audit()

"""Generate experimental sources only. Neither V0 nor the seed is modified."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess

from audit import source, seed, out, compile_with, executable, names

# Read the replacements from the same Verto file a reviewer sees. Inline
# six linear expressions to avoid allocating a wrapper on every access.
library = Path('tests/intrinsics/derived.pat').read_text()
wrappers = {}
inline = {}
for name, tag, params, result in re.findall(
        r'^derive(\w+) = (\w+)\(([^)]*)\) => ([^.]*) \.$', library, re.M):
    key = name[0].lower()+name[1:]
    wrappers[key] = ('derive'+name, tag)
    if key in {'head', 'typeOf', 'eq', 'size', 'rest', 'nil'}:
        if key == 'eq' and result.count('('+params+')') != 1:
            raise ValueError('eq requires the ordered pair once')
        inline[key] = re.sub(r'\b'+params+r'\b', '{}', result) if params else result
        if inline[key].count('{}') != bool(params):
            raise ValueError('arguments must occur exactly once')

if len(wrappers) != 18 or not set(wrappers).issubset(names):
    raise ValueError('expected the eighteen named reductions')

def variant(count, source=source, *, replacements=library):
    available = re.findall(r"^intrinsic = (\w+)\(",source,re.M)
    removed = set(wrappers)
    if count not in (11,12,18):
        raise ValueError(count)
    if count != 18:
        removed -= {'cons','bor','nth','octet','byte','same'}
    if count == 11:
        removed.remove('pick')
    target = re.compile(r'\b('+'|'.join(sorted(removed))+r')\(')

    def expand(expr):
        chunks = []
        i = 0
        while m := target.search(expr, i):
            chunks.append(expr[i:m.start()])
            depth = 1
            end = m.end()
            while depth:
                depth += (expr[end] == '(') - (expr[end] == ')')
                end += 1
            fun, tag = wrappers[m[1]]
            args = expand(expr[m.end():end-1])
            chunks.append(expand(inline[m[1]].format(args)) if m[1] in inline else f'{fun}({tag}({args}))')
            i = end
        return ''.join(chunks)+expr[i:]

    start = source.index('gen = Boot(')
    backend = source[start:]
    for name in sorted(removed):
        backend, hits = re.subn(r'(?m)^intrinsic = '+name+r'\(\) => [^.]*\.\n', '', backend)
        if hits != 1:
            raise ValueError(name)
    omit = set(inline) | (set(wrappers)-removed)
    selected = replacements if count == 18 else replacements.split('# Further substitutions')[0]
    backend += '\n'+'\n'.join(line for line in selected.splitlines()
                              if not any(line.startswith(wrappers[op][0]+' =') for op in omit))
    # Keep scanner regexes and all clauses before gen untouched.
    backend = re.sub(r'(?m)^#.*$', '', backend)
    backend = re.sub(r'=>([^.]*)\.', lambda m: '=>'+expand(m[1])+'.', backend)
    if len(removed) != count or target.search(backend) or len(re.findall(r'^intrinsic =',backend,re.M)) != len(available)-len(removed):
        raise ValueError('incomplete rewrite')
    print('removed:', ', '.join(sorted(removed)))
    print('remaining:', ', '.join(n for n in available if n not in removed))
    return source[:start]+backend

def widen(text, bits=26):
    # Capacity change must appear in both the ELF memory size and Top.
    for old, new in [('shl(n319(),n20())',f'shl(n{63+(1<<(bits-17))}(),n20())'),
                     ('Slli(Top(),Top(),N25())',f'Slli(Top(),Top(),N{bits}())')]:
        if text.count(old) != 1:
            raise ValueError(old)
        text = text.replace(old,new)
    return text

def profile(label, exe, text):
    r = subprocess.run(['build/profile', exe], input=text.encode('ascii'),
                       capture_output=True, check=True, timeout=120)
    if r.stdout != exe.read_bytes():
        raise ValueError('runner disagrees with QEMU')
    print(label, r.stderr.decode().strip())

def fixed_point(label, text, prev):
    (out/f'{label}.pat').write_text(text)
    for stage in range(1,4):
        data = compile_with(prev,text)
        print(f'{label}.{stage}',len(data),sha256(data).hexdigest(),flush=True)
        prev = executable(out/f'{label}.{stage}.elf',data)
    if any((out/f'{label}.{i}.elf').read_bytes() != data for i in (1,2)) or data == seed.read_bytes():
        raise ValueError('expected a distinct fixed point')
    profile(label,prev,text)
    # The original 61-rule output must remain exact as well.
    legacy = Path('build/legacy.pat').read_bytes()
    r = subprocess.run(['build/profile', prev], input=legacy, capture_output=True,
                       check=True, timeout=90)
    core = Path('seed/core.bin').read_bytes()
    if r.stdout[:len(core)] != core or r.stdout[524288:] != Path('seed/pool.bin').read_bytes():
        raise ValueError('legacy mismatch')
    print(label,'legacy code and pool identical')

if __name__=='__main__':
    profile('V0',seed,source)
    fixed_point('minus11',variant(11),seed)
    text = variant(12)
    small = executable(out/'small.elf', compile_with(seed,text))
    compile_with(small,text,want=2)
    print('minus12 at 2^25 cells: exhausted, status 2, no output')
    # First build a compiler whose *generator* knows the larger layout.
    wide = executable(out/'wide.elf',compile_with(seed,widen(source)))
    fixed_point('minus12',widen(text),wide)
    text = variant(18)
    intermediate = executable(out/'intermediate.elf',compile_with(wide,widen(text)))
    compile_with(intermediate,widen(text),want=2)
    print('minus18 at 2^26 cells: exhausted, status 2, no output')
    larger = executable(out/'larger.elf',compile_with(seed,widen(source,27)))
    fixed_point('minus18',widen(text,27),larger)

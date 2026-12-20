"""Keep V1's reductions without using the old cons -> cat shortcut."""
from hashlib import sha256
from pathlib import Path
import re
import sys
sys.path.insert(0, str(Path('tests/intrinsics').resolve()))
from reduce import variant, library, compile_with, executable, profile

def layout(text):
    # Map 192 Mi Cells. The lower 184 Mi Cells serve the standard allocator.
    for old,new in [('shl(n319(),n20())','shl(n1599(),n20())'),
                    ('Li(Top(),N1()),Slli(Top(),Top(),N25())',
                     'Li(Top(),N23()),Slli(Top(),Top(),N23())')]:
        if text.count(old) != 1:
            raise ValueError(old)
        text = text.replace(old,new)
    return text

def compact(src):
    repl = re.sub('^deriveCons = .+$',Path('tests/layout/slab.pat').read_text(),library,flags=re.M)
    # The two pick masks are disjoint, so addition implements their union.
    repl = repl.replace('Alternatives(c,y,n) => bor(', 'Alternatives(c,y,n) => add(')
    program = layout(variant(18,src,replacements=repl))
    if re.search(r'\b(cat|Cat|Xcat)\(',program):
        raise ValueError('unexpected concatenation')
    if re.findall(r'^intrinsic = (\w+)\(',program,re.M) != [
            'add','sub','shl','shr','band','lt','load','put']:
        raise ValueError('unexpected compact operation set')
    return program

if __name__ == '__main__':
    src = Path('build/self.pat').read_text()
    out = Path('build/compact')
    out.mkdir(exist_ok=True)
    text = compact(src)
    (out/'self.pat').write_text(text)
    exe=executable(out/'wide.elf',compile_with(Path(sys.argv[2]),layout(src)))
    for i in (1,2,3):
        data=compile_with(exe,text)
        exe=executable(out/f'B{i}.elf',data)
        if data != (out/'B1.elf').read_bytes():
            raise ValueError('unstable compact generation')
        print('compact',i,len(data),sha256(data).hexdigest(),flush=True)
    profile('compact',exe,text)

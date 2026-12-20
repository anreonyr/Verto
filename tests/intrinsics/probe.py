"""Run pure bit patterns in guest programs built from the V0 frontend."""
from pathlib import Path
from struct import pack
import re
import subprocess
from audit import source, seed, out, compile_with, executable, names, qemu
from reduce import variant

patterns = Path('tests/intrinsics/patterns.pat').read_text()
adapter = Path('tests/intrinsics/adapter.pat').read_text()
definitions = set(re.findall(r'^([a-z]\w*) =',patterns,re.M))
calls = set(re.findall(r'\b([a-z]\w*)\(', re.sub(r'(?m)^#.*$', '',patterns)))
if (calls - definitions) or set(names).intersection(calls):
    raise ValueError('symbolic patterns must be closed over their own calls')
print('closed pattern fragment:',len(definitions),'rule names, no intrinsic calls')
a = source.index('build = Image(')
b = source.index('startBuild = Mode(')
text = source[:a]+adapter+patterns+source[b:]
mask = (1<<64)-1
edges = [0,1,31,32,63,64,65,127,1<<63,(1<<63)-1,mask,0xfedcba9876543210]
pairs = sorted({(x,y) for s in (range(16),edges) for x in s for y in s})

def exercise(exe, data, expected, status=0):
    result = subprocess.run([qemu,str(exe)],input=data,capture_output=True,timeout=60)
    if result.returncode!=status or result.stdout!=expected:
        raise ValueError((exe,result.returncode,len(result.stdout),len(expected),result.stderr))

def test(label, program):
    (out/f'{label}.pat').write_text(program)
    exe = executable(out/f'{label}.elf', compile_with(seed,program))
    for start in range(0,len(pairs),32):
        rows = []
        expected = bytearray()
        for x,y in pairs[start:start+32]:
            rows.append(f'a{x>>32} = b{x&0xffffffff}(c{y>>32},d{y&0xffffffff}) => X() .')
            expected.extend(pack('<8Q',(x+y)&mask,(x-y)&mask,x&y,x|y,x==y,x<y,
                                 (x<<(y&63))&mask,x>>(y&63)))
        exercise(exe,'\n'.join(rows).encode(),expected)
    exercise(exe,b'd = T() => X() .',pack('<Q',0xffffffff00000405))
    exercise(exe,b'e = T() => X() .',b'',3)
    exercise(exe,b'o = T() => X() .',b'',3)
    print(label, len(pairs),'pairs x 8 operations; layout, order and store checks passed; strict pick and decimal overflow rejected')

test('bits',text)
test('reduced-bits',variant(12,text))
test('compact-bits',variant(18,text))

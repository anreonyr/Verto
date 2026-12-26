"""The exchange is explicitly linked. A spelling alone never selects it."""
from pathlib import Path
import subprocess as sp, tempfile, sys, runpy

if not __debug__: raise RuntimeError('enable assertions')
compiler=Path(sys.argv[1]).resolve(strict=True)
def run(args,data=b''):
    return sp.run(args,input=data,capture_output=True,timeout=45)

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    def write(name,text):
        path=root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(text+'\n')
    def make(binding=''):
        write('Build.vt','check () => ("Compiler","Main",()'+binding+')')
        return run(['build/supply',compiler,root,'check'])
    write('Project/Compiler.vt','Provide () => ("Compiler","Code",())\nMain () => (("Program.vt"),"",(),"Main")')
    write('Code/Program.vt','Main xs => Exchange xs\nExchange xs => xs')
    normal=make()
    assert normal.returncode==0 and normal.stdout[:4]==b'\x7fELF'
    image=root/'app'
    image.write_bytes(normal.stdout)
    data=bytes(range(256))
    result=run(['build/run',image],data)
    assert result.returncode==0 and result.stdout==data
    changed=make(',("Compiler","Exchange")')
    assert changed.returncode==0 and changed.stdout!=normal.stdout
    for invalid in [',("Compiler","Absent")',',("Missing","Exchange")',',("Compiler")',',("Compiler","Exchange"),()']:
        p=make(invalid)
        assert (p.returncode,p.stdout)==(1,b''),invalid
    p=run(['build/supply',root/'not-a-compiler',root,'check'])
    assert (p.returncode,p.stdout)==(1,b'')
    def frame(b):return str(len(b)).encode()+b':'+b+b','
    # Input after the initial goal and script is not an answer source.
    p=run(['build/run',compiler],b'\1'+frame(b'check')+frame(b'check () => ((),"OK")')+frame(b'foreign')+frame(b'ignored'))
    assert (p.returncode,p.stdout)==(1,b'')
    print('PASS ordinary Exchange, explicit binding, missing binding, bad seed and extra initial bytes')

# Bind the existing closed-packet suite to this out-of-tree build.
folder=Path(__file__).resolve().parents[3]/'source/Language/Assembly/test'
if (compiler.parent/'interpret.elf').exists():
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp,'support.py').write_text('from pathlib import Path\nBUILD=Path('+repr(str(compiler.parent))+')\ndef target(name):return BUILD/(name+".elf")\n')
        sys.path[:0]=[tmp,str(folder)]
        runpy.run_path(str(folder/'test_packets.py'),run_name='__main__')

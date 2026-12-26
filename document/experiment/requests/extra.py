"""Check demand of declarations, two-character file names and ordinary control words."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys,subprocess
from cold import parse
if not __debug__:raise RuntimeError('assertions required')
compiler=Path(sys.argv[1]).resolve()
with TemporaryDirectory() as tmp:
    home=Path(tmp)
    src=home/'files'
    def put(p,t):
        file=src/p
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_text(t+'\n')
    def build(want):
        p=subprocess.run(['build/supply',compiler,src,'task',home/'data'],capture_output=True,timeout=30)
        if want is None:
            assert p.returncode==1 and not p.stdout
            return
        assert p.returncode==0,p.stderr[-200:]
        (home/'out').write_bytes(p.stdout)
        assert subprocess.check_output(['build/run',home/'out'],input=b'',stderr=subprocess.DEVNULL)==want
        return parse((home/'data').read_bytes())[2]
    put('Build.vt','task () => ("X","Entry",())')
    put('Project/X.vt','Provide () => ("X","A",())\nMain () => (("AB",("P","Q")),"",(),"Entry")')
    put('A/AB','Entry () => Read ()')
    put('Project/P.vt','Provide () => ("P","B",(("Q","","C")))\nMain () => Missing ()\nMissing (1) => 0')
    put('B/C','Read () => (77)')
    files=build(b'M')
    assert set(files)=={'Project/X.vt','Project/P.vt','A/AB','B/C'}
    put('Project/Duplicate.vt','Provide () => ("P","D",())')
    assert files==build(b'M')
    old=(src/'Project/P.vt').read_text()
    (src/'Project/P.vt').unlink()
    build(None)
    put('Project/P.vt',old)
    put('Project/X.vt','Provide () => ("X","A",())\nMain () => (("AB",("P","Q")),"",(),"Entry")\nAlias () => (("AB",("P","Q")),"",(),"Entry")')
    put('Build.vt','task () => ("X","Entry",(("X","X","Alias",())))')
    assert set(build(b'M'))==set(files)
    print('PASS two-letter local file, one-letter pair, no search for other names, explicit entry')

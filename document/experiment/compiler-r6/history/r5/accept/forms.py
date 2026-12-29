"""Run the user-defined radix and width rules against independent examples."""
from pathlib import Path
import sys,subprocess,tempfile
root=Path(__file__).resolve().parents[1]
guest,compiler=[Path(x).resolve() for x in sys.argv[1:]]
def run(img,data):
    return subprocess.run([guest,img],input=data,capture_output=True,timeout=45)
def bits(value,width):
    return format(value,'0'+str(width)+'b').replace('0','.').replace('1','*').encode()
with tempfile.TemporaryDirectory() as tmp:
    elf=Path(tmp)/'form.elf'
    compiled=run(compiler,(root/'rules/Form.vt').read_bytes())
    if compiled.returncode or not compiled.stdout.startswith(b'\x7fELF'):raise ValueError(compiled.stderr)
    elf.write_bytes(compiled.stdout)
    results={b'':bits(114514,64),b'X':bits(0x1000,64),b'R':bits(5,5),
             b'0':bits(0,5),b'1':bits(31,5),b'3':bits(2**64-1,64)}
    results.update({b'P':bits(5,5)+b':'+bits(4096,64),b'S':b'Y',b'T':b'N'})
    results.update({bytes([c]):bytes([c]) for c in b'ABCDEF'})
    for sample,want in results.items():
        outcome=run(elf,sample)
        if outcome.returncode or outcome.stdout!=want: raise ValueError((sample,want,outcome.stdout,outcome.stderr))
    print('PASS',len(results),'literal, conversion and tagged relationship probes. Decimal 114514, Hex 1000, u5 and u64 boundaries.')
    for key in (b'2',b'4',b'5',b'6'):
        p=run(elf,key)
        if p.returncode!=1 or p.stdout: raise ValueError((key,p.returncode,p.stdout,p.stderr))
    print('PASS 4 demanded failures: u5 and u64 overflow, invalid decimal digit, empty numeral.')

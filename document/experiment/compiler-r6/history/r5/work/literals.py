"""After building ./guest, execute in this directory."""
from pathlib import Path
import subprocess as sp
import tempfile
def run(img,data):
    p=sp.run(['./guest',img],input=data,capture_output=True,timeout=60)
    if p.returncode not in (0,1): raise RuntimeError(p.stderr)
    return p.returncode,p.stdout
def check(condition,reason):
    if not condition: raise ValueError(reason)
def compile_ok(text):
    rc,code=run('Verto.elf',text)
    check(rc==0 and code[:4]==b'\x7fELF',text[:120])
    return code
with tempfile.TemporaryDirectory() as temp:
    test=Path(temp)/'case.elf'
    hello=Path('Hello.vt').read_bytes()
    test.write_bytes(compile_ok(hello))
    for name,output in [(b'V',b'OK\n'),(b'Z',b'?\n'),(b'',b'?\n')]:
        check(run(test,name)==(0,output),str(name))
    esc={10:b'n',9:b't',13:b'r',0:b'0',39:b"'",92:b'\\',34:b'"'}
    def literal(i):
        return b"'" + (b'\\'+esc[i] if i in esc else bytes([i])) + b"'"
    entries=list(range(128))
    for k in range(0,len(entries),12):
        values=entries[k:k+12]
        def program(parts):
            return b'\n;; ignore quotes \'\r\nMain _ => ('+b', '.join(parts)+b') ;; "//\r\n'
        data=compile_ok(program([literal(i) for i in values]))
        check(data==compile_ok(program([str(i).encode() for i in values])),'decimal equivalence')
        test.write_bytes(data)
        check(run(test,b'')==(0,bytes(values)),str(values))
    for bad in [b"''",b"'ab'",b"'\\q'",b"'\\'",b"'\n'",b"'a",b"'\xc3\xa9'"]:
        check(run('Verto.elf',b"\nMain _ => ("+bad+b")\n")== (1,b''),str(bad))
    print('PASS 128 ASCII values, equivalent decimal ELF and output; 3 local cases, 7 invalid literals')

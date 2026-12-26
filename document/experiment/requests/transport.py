from tempfile import TemporaryDirectory
from subprocess import run
from pathlib import Path
import os
def frame(s):
 b=s.encode()
 return str(len(b)).encode()+b':'+b+b','
with TemporaryDirectory() as tmp:
 p=Path(tmp)/'root'
 def write(k,s):
  f=p/k;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(s)
 seen=[]
 def check(k,s='A',status=0):
  tr=Path(tmp)/'record'
  tr.write_bytes(b'\x01'+frame('goal')+frame('test')+frame(k)+frame(s))
  q=run(['build/supply','--check',p,'goal',tr],capture_output=True,timeout=2)
  assert q.returncode==status,(k,q.returncode,q.stderr)
  seen.append(k)
 write('Build.vt','test')
 write('Compiler.vt','A')
 write('Compiler/Project.vt','A')
 write('Compiler/Machine/Project.vt','A')
 write('Compiler/Machine/source/ISA.vt','B')
 write('Compiler/Machine/ISA.vt','A')
 write('Compiler/source/Machine/ISA.vt','C')
 write('Lib_3/W-8/1.bin','A')
 for k,s in [('Compiler.vt','A'),('Compiler/Project.vt','A'),('Compiler/Machine/Project.vt','A'),('Compiler/Machine/source/ISA.vt','B'),('Compiler/Machine/ISA.vt','A'),('Compiler/source/Machine/ISA.vt','C'),('Lib_3/W-8/1.bin','A'),('@/goal/slot','unused')]:
  check(k,s)
 write('Compiler/Machine/ISA.vt','D')
 check('Compiler/Machine/ISA.vt','A',1)
 (p/'Alias').symlink_to('Compiler')
 (p/'Proxy.vt').symlink_to('Compiler.vt')
 os.mkfifo(p/'pipe')
 for k in ['1Bad/x','_/x','d.ot/x','.hidden/x','.secret','abc x','../x']:
  write(k,'A')
 for k in ['1Bad/x','_/x','d.ot/x','.hidden/x','.secret','abc x','../x','Compiler//Project.vt','Compiler/','/Compiler.vt','Alias/Project.vt','Proxy.vt','pipe','Compiler','Compiler.vt\0x','']:
  check(k,status=1)
 print('PASS',len(seen),'loader checks')

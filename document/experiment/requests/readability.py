"""Read sizeof/structure probes from 42466fc and a2c33f8, and optional further SOURCE directories.
Usage: python3 readability.py [--only] [NAME=path/to/source ...]
"""
from pathlib import Path
import csv,sys,re
sets={}

for spec in sys.argv[1:]:
 if spec=='--only':continue
 name,path=spec.split('=',1);sets[name]=Path(path)
def measure(version,kind,files):
 lines=0;data=0;longest=0;depth=0;local=0;public=0;wide=0;paren=0;paths=0
 for f in files:
  b=f.read_bytes();data+=len(b);stack=0
  for row in b.decode().splitlines():
   row=row.split('//',1)[0].rstrip()
   if not row:continue
   lines+=1
   words=re.findall(r'"([^"]*)"',row)
   for w in words:
    parts=w.split('/')
    local+=int('Local' in parts)
    public+=int('Public' in parts)
    paths+=int('/' in w)
   longest=max(longest,len(row))
   wide+=int(len(row)>100)
   for ch in re.sub(r'"[^"]*"','',row):
    if ch=='(':stack+=1;paren+=1;depth=max(depth,stack)
    elif ch==')':stack-=1
  assert stack==0,(f,stack)
 return [version,kind,len(files),data,lines,longest,wide,depth,paren,paths,local,public]
w=csv.writer(sys.stdout,delimiter='\t',lineterminator='\n')
w.writerow(['version','scope','fileCount','bytes','codeLines','maxCols','over100Cols','maxDepth','pairs','slashStrings','LocalSegments','PublicSegments'])
for name,src in sets.items():
 build=[src/'Build.vt']
 decl=sorted((src/'Project').rglob('*.vt')) if (src/'Project').is_dir() else sorted(src.rglob('Project.vt'))
 for group,files in [('Build',build),('Projects',decl),('Build+Projects',build+decl)]:
  w.writerow(measure(name,group,files))
 for x in decl:w.writerow(measure(name,str(x.relative_to(src)),[x]))

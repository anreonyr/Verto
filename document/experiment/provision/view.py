"""Publish explicitly selected roots, then answer only exact guest requests.
The host transports files and the compiler's generator jobs. No Verto parser.
"""
from pathlib import Path
import sys, subprocess, tempfile, hashlib, json, re, stat
from collections import defaultdict

def require(ok, detail):
    if not ok:
        raise ValueError(detail)

def valid(s):
    return bool(re.fullmatch('[A-Za-z_-][A-Za-z0-9_-]*',s)) and s!='_'

def address(s):
    require(all(valid(x) for x in s.split('/')),s)
    return s

def filename(s):
    require(re.fullmatch('[A-Za-z0-9_-][A-Za-z0-9_.-]*',s),s)
    return s

def plain(base,key):
    p=Path(base)
    for part in key.split('/'):
        filename(part)
        p=p/part
        require(not p.is_symlink(),p)
    require(stat.S_ISREG(p.lstat().st_mode),p)
    return p

def sha(b):
    return hashlib.sha256(b).hexdigest()

def frame(b):
    return str(len(b)).encode()+b':'+b+b','

def run(image,data,trace):
    p=subprocess.run(['build/run',image],input=data,capture_output=True,timeout=300)
    if p.returncode:
        raise ValueError((str(image),p.stderr[-180:]))
    steps=int(re.search(rb'exit=0 steps=(\d+)',p.stderr)[1])
    trace.append(steps)
    return p.stdout

def publish(root,locations,tool,out):
    """Commit one finite set. No search path, overwrites, or input from directory order."""
    out=Path(out)
    require(not out.exists(),out)
    out.parent.mkdir(parents=True,exist_ok=True)
    records={}
    costs={}
    for path in locations:
        desc=plain(root,address(path)+'/Project.vt').read_bytes()
        timing=[]
        data=run(tool,b'\0'+frame(path.encode())+desc,timing)
        fields=data.split(b'\0')
        require(fields[-1]==b'' and len(fields)%2==1 and len(fields)>=3,'binding')
        name=address(fields[0].decode('ascii'))
        require(name not in records,'duplicate provider '+name)
        require(fields[1].decode('ascii')==path,'origin')
        for target in fields[3:-1:2]:
            directory,_,leaf=target.decode('ascii').rpartition('/')
            if directory:address(directory)
            filename(leaf)
        records[name]=[path,sha(desc),b''.join(frame(x) for x in fields[1:-1]).hex()]
        costs[name]=timing[0]
    groups=defaultdict(dict)
    for name,record in records.items():
        groups[name.split('/')[0]][name]=record
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        tree=Path(tmp)/'view'
        tree.mkdir()
        for key,group in groups.items():
            (tree/key).write_text(json.dumps(group,sort_keys=True))
        (tree/'.tool').write_bytes(Path(tool).read_bytes())
        tree.rename(out)
    return costs

class View:
    def __init__(self,root,bindings):
        self.root=Path(root)
        self.bindings=Path(bindings)
        self.reads={}
        self.shards={}
        self.providers={}
        self.keys={}
        self.paths={}
        self.lookup=[]
    def read(self,path):
        if path not in self.reads:
            self.reads[path]=plain(self.root,path).read_bytes()
        return self.reads[path]
    def load(self,key):
        if key=='Build.vt':return self.read(key)
        owner,sep,leaf=key.rpartition('/')
        require(sep,key)
        filename(leaf)
        shard=address(owner).split('/')[0]
        if shard not in self.shards:
            group=json.loads(plain(self.bindings,shard).read_text())
            manifest=b''.join(frame(k.encode())+frame(bytes.fromhex(v[2])) for k,v in group.items())
            self.shards[shard]=manifest,{v[0]:(k,v[1]) for k,v in group.items()}
        manifest,origins=self.shards[shard]
        reply=run(self.bindings/'.tool',b'\1'+frame(key.encode())+manifest,self.lookup)
        origin,relative=reply.decode('ascii').split('\0')
        name,digest=origins[origin]
        if name not in self.providers:
            descriptor=self.read(origin+'/Project.vt')
            require(sha(descriptor)==digest,'republish '+name)
            self.providers[name]=descriptor
        self.paths[key]=origin+'/'+relative
        self.keys[key]=self.read(self.paths[key])
        return self.keys[key]

def apply(job,trace,tmp):
    data=bytearray()
    i=0
    while True:
        if job[i]==0:
            i+=1
            if job[i]==0:break
            require(job[i]==1,'bad escape')
            data.append(0)
        else:data.append(job[i])
        i+=1
    image=Path(tmp)/'producer.elf'
    image.write_bytes(job[i+1:])
    return run(image,bytes(data),trace)

def build(root,bindings,goal,dest,seed=Path('tool/seed.elf')):
    view=View(root,bindings)
    packet=b'\1'+frame(goal.encode())+frame(view.load('Build.vt'))
    trace=[]
    claimed=set()
    generated=[]
    with tempfile.TemporaryDirectory() as tmp:
        while True:
            response=run(seed,packet,trace)
            mode,body=response[0],response[1:]
            if mode==0:
                require(body.startswith(b'\x7fELF'),'invalid result')
                break
            require(mode in (1,2) and body,'bad request')
            while body:
                key,sep,body=body.partition(b'\0')
                require(sep and key and key not in claimed,key)
                claimed.add(key)
                name=key.decode('ascii')
                if mode==1:
                    data=view.load(name)
                else:
                    generated.append(name)
                    data=apply(body,trace,tmp)
                    body=b''
                packet+=frame(key)+frame(data)
    stats=dict(goal=goal,steps=sum(trace),lookup_steps=sum(view.lookup),total_steps=sum(trace)+sum(view.lookup),rounds=trace,providers=list(view.providers),
               paths=view.paths,reads=list(view.reads),generated=generated,elf=len(body),sha=sha(body))
    dest=Path(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.with_suffix('.src').write_bytes(packet)
    dest.with_suffix('.elf').write_bytes(body)
    dest.with_suffix('.json').write_text(json.dumps(stats,indent=2))
    return view,stats

def snapshot(view,dest):
    """Materialize only the bytes actually requested. Replay with stock supply."""
    dest=Path(dest)
    dest.mkdir()
    (dest/'Build.vt').write_bytes(view.reads['Build.vt'])
    files={k+'/Project.vt':v for k,v in view.providers.items()}
    files.update(view.keys)
    for key,data in files.items():
        p=dest
        names=key.split('/')
        for i,name in enumerate(names[:-1]):
            p=p/name
            if '/'.join(names[:i+1])+'/Project.vt' in files and names[i+1:]!=['Project.vt']:
                p=p/'source'
        p.mkdir(parents=True,exist_ok=True)
        (p/names[-1]).write_bytes(data)

if __name__=='__main__':
    op,root,bindings,*args=sys.argv[1:]
    if op=='publish':
        print(json.dumps(publish(root,args[1:],args[0],bindings),indent=2))
    elif op=='build':
        goal,dest,*extra=args
        view,stats=build(root,bindings,goal,dest)
        if extra:snapshot(view,extra[0])
        print(goal,stats['steps'],stats['elf'],stats['sha'])
    else:raise ValueError(op)

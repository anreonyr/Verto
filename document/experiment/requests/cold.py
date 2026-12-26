"""Take a completed packet, copy ONLY the physical answers and rebuild from scratch."""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil, subprocess, sys
def parse(data):
    assert data[0]==1
    i=1
    def record():
        nonlocal i
        j=data.index(b':',i)
        end=j+1+int(data[i:j])
        part=data[j+1:end]
        assert data[end:end+1]==b','
        i=end+1
        return part
    target=record().decode('ascii')
    script=record()
    files={}
    while i<len(data):
        key=record().decode('ascii')
        assert key not in files and not key.startswith('/') and '..' not in key.split('/')
        files[key]=record()
    return target,script,files

def cold(base,goal,seed,repetitions):
    packet=(base/(goal+'.src')).read_bytes()
    expected=(base/(goal+'.elf')).read_bytes()
    target,script,files=parse(packet)
    assert goal==target
    with TemporaryDirectory() as temp:
        isolated=Path(temp)
        for name in ['run','supply']:
            (isolated/'build').mkdir(exist_ok=True)
            shutil.copy2('build/'+name,isolated/'build'/name)
        shutil.copyfile(seed,isolated/'previous')
        tree=isolated/'tree'
        tree.mkdir()
        for name,data in [('Build.vt',script),*files.items()]:
            if name.startswith('@/'):continue
            dest=tree/name
            dest.parent.mkdir(exist_ok=True,parents=True)
            dest.write_bytes(data)
        for generation in range(repetitions):
            result=subprocess.run(['build/supply','previous','tree',goal,'packet'],cwd=isolated,capture_output=True,timeout=500)
            assert not result.returncode,result.stderr[-420:]
            assert result.stdout==expected and (isolated/'packet').read_bytes()==packet
            if goal=='core':
                (isolated/'previous').write_bytes(result.stdout)
            print('PASS',goal,generation+1,len(files),'keys',len(expected),'bytes including independent generation of',sum(k.startswith('@/') for k in files),'slots',flush=True)
if __name__=='__main__':
    if not __debug__:raise ValueError('assertions required')
    for item in sys.argv[2:]:
        base=Path(sys.argv[1])
        cold(base,item,base/'core.elf',2 if item=='core' else 1)

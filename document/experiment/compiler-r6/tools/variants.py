"""Build only through Publish.vt and the guest compiler. Audit every changed module."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from difflib import unified_diff
import json
from pathlib import Path
import subprocess
from common import ROOT, GUEST, RELEASE, SOURCE, compile_file, digest, record, require, run
from meter import directory

MANIFEST=ROOT/'src/Modules'
PLAN=ROOT/'tests/impact.json'
SELF={'v2','layout','registers','buffer'}


def modules(root=ROOT/'src',replace=None):
    names=(root/'Modules').read_text('ascii').splitlines()
    require(len(names)==len(set(names)) and set(names)==
            {p.relative_to(root).as_posix() for p in root.rglob('*.vt')},'module inventory')
    return {name:(replace/name if replace and (replace/name).is_file() else root/name)
            for name in names}


def publish(out,compiler,vm,src=ROOT/'src',overlay=None):
    args=['sh','tools/publish.sh',vm,compiler,out,src]
    if overlay:args.append(overlay)
    subprocess.run(args,cwd=ROOT,check=True,timeout=420)
    paths=modules(src,overlay)
    # Transport check only. This verifier never assembles or rewrites the source.
    frames=(out/'units').read_bytes().split(b'\0')
    require(len(frames)==2*len(paths)+1 and frames[-1]==b'','bad archive framing')
    for index,(name,member) in enumerate(paths.items()):
        require(frames[2*index]==name.encode() and frames[2*index+1]==member.read_bytes(),
                'changed transport',name)
    emitted=out/'Verto.vt'
    return dict(publisher=digest(ROOT/'tools/Publish.vt'),compiler=digest(compiler),
                generator=digest(out/'Publish.elf'),manifest=digest(src/'Modules'),
                archive=digest(out/'units'),source=digest(emitted),bytes=emitted.stat().st_size,
                modules={name:digest(f) for name,f in paths.items()},
                guest=[json.loads((out/(key+'.json')).read_bytes()) for key in ('generator','publish')])


def prepare(name,folder,compiler,vm,instruments):
    plan=json.loads(PLAN.read_bytes())[name]
    overlay=ROOT/'variants'/name
    out=folder/name
    out.mkdir(parents=True)
    available=sorted(p.relative_to(overlay).as_posix() for p in overlay.rglob('*.vt'))
    require(available==sorted(plan),'overlay inventory',name,available,plan)
    originals=modules()
    changed=modules(replace=overlay)
    actual=[path for path in originals if digest(originals[path])!=digest(changed[path])]
    require(sorted(plan)==sorted(actual),'unplanned change',name,actual)
    patch=''.join(''.join(unified_diff(originals[f].read_text().splitlines(True),
                         changed[f].read_text().splitlines(True),'src/'+f,'variants/'+name+'/'+f))
                  for f in actual)
    (out/'modules.diff').write_text(patch)
    p=publish(out,compiler,vm,overlay=overlay)
    require(p['source']!=digest(SOURCE),'unchanged compiler',name)
    result=dict(variant=name,planned=plan,actual=actual,plan_sha256=digest(PLAN),publication=p,
                changes={n:[digest(originals[n]),p['modules'][n]] for n in actual},
                fixed_runtime=all(digest(originals[n])==v for n,v in p['modules'].items() if n.startswith('Runtime/')))
    require(result['fixed_runtime'],'changed runtime')
    src=out/'Verto.vt'
    cc=out/'cc.elf'
    result['cc']=compile_file(compiler,src,cc,vm=vm)
    require(cc.read_bytes()!=compiler.read_bytes(),'unchanged variant',name)
    if name in SELF:
        host=instruments/'buffer' if name=='buffer' else vm
        g2,g3=out/'g2.elf',out/'g3.elf'
        result['g2']=compile_file(cc,src,g2,vm=vm)
        result['g3']=compile_file(g2,src,g3,vm=host)
        require(g2.read_bytes()==g3.read_bytes(),'no fixed point',name)
        if name=='v2':
            require(cc.read_bytes()==g2.read_bytes(),'dialect switch changed target')
        else:
            require(cc.read_bytes()!=g2.read_bytes(),'ineffective target change',name)
        result['directory']=directory(g3.read_bytes())
        result['host']=host.name
    result['passed']=True
    record(out/'result.json',result)
    print('PASS',name,'+'.join(actual),result.get('g3',result['cc'])['elf'],flush=True)
    return name,result


def build(folder,compiler=RELEASE,vm=GUEST,instruments=ROOT/'build',jobs=2,names=None):
    plan=json.loads(PLAN.read_bytes())
    names=names or list(plan)
    require(set(plan)=={p.name for p in (ROOT/'variants').iterdir() if p.is_dir()},'variant set')
    with ThreadPoolExecutor(jobs) as pool:
        results=dict(pool.map(lambda n:prepare(n,folder,compiler,vm,instruments),names))
    record(folder/'matrix.json',results)
    return results


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--compiler',type=Path,default=RELEASE)
    parser.add_argument('--vm',type=Path,default=GUEST)
    parser.add_argument('--instruments',type=Path,default=ROOT/'build')
    parser.add_argument('--jobs',type=int,default=2)
    parser.add_argument('--only',nargs='+')
    a=parser.parse_args()
    build(a.output.resolve(),a.compiler.resolve(),a.vm.resolve(),a.instruments.resolve(),a.jobs,a.only)

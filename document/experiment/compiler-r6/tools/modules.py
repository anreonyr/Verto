"""Audit a finished publication and the dependencies of ordinary Verto rules."""
import argparse
from collections import defaultdict,Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
import subprocess
from common import ROOT,R5,GUEST,RELEASE,SOURCE,compile_file,require,digest,record,run
from variants import modules,publish
from meter import observe
from trajectory import counts

IDENT=re.compile(r'\b(?:[A-Z][A-Za-z0-9]*|[iu]\d+)\b')
QUOTED=re.compile(r'''"[^"\n]*"|'(?:\\.|[^'\n])'|;;[^\n]*''')
TOP=re.compile(r'^@?([a-zA-Z][a-zA-Z0-9]*)\b')
METHOD=re.compile(r'^    ([A-Z][a-zA-Z0-9]*)\b[^=]*=>')
SOURCE_LABEL=';; @source '


def closure(roots,edges):
    found=set()
    work=list(roots)
    while work:
        name=work.pop()
        if name in found:continue
        found.add(name)
        work.extend(edges.get(name,set())-found)
    return found


def inventory(files,output=None):
    """Conservative spelling index for review. It has no role in producing program text."""
    owners={}
    graph=defaultdict(set)
    modules_used=defaultdict(set)
    by_file={}
    for name,f in files.items():
        raw=f.read_bytes()
        require(b'\0' not in raw and b'\t' not in raw and b'\r' not in raw and raw.endswith(b'\n'),
                'expected clean ASCII and LF',name)
        lines=raw.decode('ascii').splitlines()
        require(len(lines)>1 and not lines[1].startswith('//%v1') and
                any(x.startswith(';;') for x in lines[1:5]),'module preamble',name)
        header=lines[0].split()
        by_file[name]=dict(sha256=digest(raw),lines=len(lines),headers=header,entry='v2',exports=[])
        def register(token,kind,row):
            require(token not in owners,'duplicate owner',token,name,owners.get(token))
            owners[token]=dict(file=name,kind=kind,line=row)
            by_file[name]['exports'].append(token)
        for token in header:
            require(IDENT.fullmatch(token),'invalid external',token)
            register(token,'identity',1)
        current=None
        receiver=False
        for row,line in enumerate(lines[1:],2):
            require(line==line.rstrip() and (len(line)-len(line.lstrip()))%4==0,'indent',name,row)
            code=QUOTED.sub('',line)
            top=TOP.match(code)
            method=METHOD.match(code) if receiver else None
            if top or method:
                hit=top or method
                if top:receiver=code.startswith('@')
                token=hit[1]
                require(IDENT.fullmatch(token),'expected a descriptive top-level name',token)
                if current!=token:
                    register(token,'method' if method else 'template' if receiver else 'rule',row)
                current=token
                code=code[hit.end():]
            # The literal Cell { ... } is language syntax. A standalone
            # Cell token can also denote the legacy dollar mark.
            clean=re.sub(r'\bCell(?=\s*\{)','',code)
            if not clean.strip():continue
            require(current,'missing owner',name,row)
            graph[current].update(IDENT.findall(clean))
            if name.startswith('Runtime/'):
                require(not re.search(r'(?<![A-Za-z])\d',clean),'representation literal in runtime',name,row)
    unknown=set().union(*graph.values())-owners.keys()
    require(not unknown,'unresolved external relations',sorted(unknown))
    for name,targets in graph.items():
        owner=owners[name]['file']
        for other in targets:
            dest=owners[other]['file']
            if dest!=owner:modules_used[owner].add(dest)
    active=closure(['RunStream'],graph)
    outward=sorted({owners[t]['file'] for t in active if not owners[t]['file'].startswith('Runtime/')})
    require(not any(n.startswith(('Target/','Machine/')) for n in outward),'physical Runtime dependency',outward)
    require({'ClaimSlot','AllocateSlot','SweepArena','OpenDelay','TakeFirst','ReturnSlot','AttachPair',
             'PublishKind','Scan','ReceiveInput','SendOutput','CollectRoots'}<=active,'missing runtime actions')
    # In particular, a second helper in a common module cannot mask an ISA
    # identity or a physical binding. The designated lowering functions are
    # checked separately, after the target has been selected.
    forbidden=[(k,t) for k,v in graph.items() for t in v if not owners[k]['file'].startswith('Target/')
               and owners[t]['file'].startswith('Target/') and owners[t]['kind']=='identity']
    require(not forbidden,'target identities outside implementation',forbidden)
    if output:
        published=output.read_text('ascii').splitlines()
        names=published[0].split()
        expected=[t for f in by_file.values() for t in f['headers']]
        require(names==expected and len(names)==len(set(names)),'wrong names or order')
        index=[(i+1,line[len(SOURCE_LABEL):]) for i,line in enumerate(published)
               if line.startswith(SOURCE_LABEL)]
        require(list(files)==[name for _,name in index],'bad release spans')
        for pos,name in index:
            by_file[name]['start']=pos
            tail=files[name].read_text('ascii').splitlines()[1:]
            require(published[pos:pos+len(tail)]==tail,'body changed by publisher',name)
        for t in owners.values():
            t['release']=1 if t['kind']=='identity' else by_file[t['file']]['start']+t['line']-1
    return dict(files=by_file,owners=owners,relations={n:sorted(graph[n]) for n in sorted(owners)},
                imports={n:sorted(modules_used[n]) for n in sorted(files)},
                runtime={'reachable':sorted(active),'outside_files':outward},forbidden=forbidden)


def write_index(out,info):
    record(out/'dependencies.json',info)
    names=info['owners']
    with (out/'locations.tsv').open('w') as table:
        print('name\tmodule\tline\trelease\tkind',file=table)
        for k,v in sorted(names.items()):
            print(k,v['file'],v['line'],v['release'],v['kind'],sep='\t',file=table)
    with (out/'dependencies.dot').open('w') as diagram:
        print('digraph Modules { rankdir=LR;',file=diagram)
        for name,others in info['imports'].items():
            for other in others:
                print(f'  "{name}" -> "{other}";',file=diagram)
        print('}',file=diagram)


def verify_inventory(out,config):
    info=inventory(modules(),SOURCE)
    write_index(out,info)
    base=info['files']
    checks={}
    for plan,listed in json.loads((ROOT/'tests/impact.json').read_bytes()).items():
        files=modules(replace=ROOT/'variants'/plan)
        actual=inventory(files,config/plan/'Verto.vt')
        diff=[name for name,v in actual['files'].items() if base[name]['sha256']!=v['sha256']]
        overlay=json.loads((config/plan/'result.json').read_bytes())
        require(sorted(diff)==sorted(listed)==sorted(overlay['actual'])
                and actual['runtime']==info['runtime'] and
                all(overlay['publication']['modules'][k]==v['sha256'] for k,v in actual['files'].items()),
                'target substitution exceeded plan',plan)
        checks[plan]=dict(planned=listed,changed=diff,affected_dependencies={
            file:dict(before=info['imports'][file],after=actual['imports'][file])
            for file in files if info['imports'][file]!=actual['imports'][file]},
            runtime_unchanged=True,unresolved=0)
    require(set(info['runtime']['outside_files'])=={
        'Compilation/Dependency.vt','Structure/Tree.vt','Structure/Choice.vt'},'unexpected helper')
    # A name-only search of Runtime would miss this target operation
    # hidden behind a generic helper. The reachability check must reject it.
    scratch=out/'transitive'
    (scratch/'Runtime').mkdir(parents=True)
    (scratch/'Structure').mkdir()
    rt='Runtime/Process.vt'
    helper='Structure/Tree.vt'
    (scratch/rt).write_text((ROOT/'src'/rt).read_text().replace('Cell { Frontier ArenaBase }',
                                                          'Cell { Frontier LeakedBinding ArenaBase }'))
    (scratch/helper).write_text((ROOT/'src'/helper).read_text()+'\nLeakedBinding x => Pinned x\n')
    try:inventory(modules(replace=scratch))
    except ValueError as err:
        require(err.args[0]=='physical Runtime dependency','wrong negative control',err)
        control=str(err)
    else:raise ValueError('missed hidden binding')
    record(out/'impacts.json',dict(variants=checks,negative=control))
    print('PASS source ownership',len(base),'modules',len(info['owners']),'names,',
          len(info['runtime']['reachable']),'transitive runtime names, 8 isolated overlays',flush=True)
    return dict(modules=len(base),names=len(info['owners']),runtime=info['runtime'],impacts=checks)


def direct_build(directory,compiler,vm,expected=None):
    # Stream a project straight into the compiler. The second build reads
    # exactly one saved source file. Check both processes, including SIGPIPE.
    with (directory/'units').open('rb') as units, (directory/'generator-direct.json').open('wb') as stats:
        producer=subprocess.Popen([vm,directory/'Publish.elf'],stdin=units,
                                  stdout=subprocess.PIPE,stderr=stats)
        try:
            sink=subprocess.run([vm,compiler],stdin=producer.stdout,capture_output=True,timeout=480)
        finally:
            producer.stdout.close()
            rc=producer.wait(timeout=120)
    require(rc==sink.returncode==0 and sink.stdout[:4]==b'\x7fELF','project build failed',sink.stderr[:128])
    if expected is not None:require(sink.stdout==expected,'direct input changed release')
    source=directory/'Verto.vt'
    file=directory/'single.elf'
    single=compile_file(compiler,source,file,vm=vm)
    require(sink.stdout==file.read_bytes() and single['guest']==json.loads(sink.stderr)
            and json.loads((directory/'generator-direct.json').read_bytes())==
                json.loads((directory/'publish.json').read_bytes()),'project/file mismatch')
    return dict(project=digest(sink.stdout),single=single)


def same_source(out,compiler,vm):
    out.mkdir(parents=True)
    base=out/'original'
    before=publish(base,compiler,vm)
    require((base/'Verto.vt').read_bytes()==SOURCE.read_bytes(),'wrong default publication')
    verified=direct_build(base,compiler,vm,compiler.read_bytes())
    override=out/'edit'
    override.mkdir()
    focus=override/'Main.vt'
    original=ROOT/'src/Main.vt'
    marker=b'[0 : _] => "OK"'
    require(original.read_bytes().count(marker)==1,'ambiguous mutation')
    focus.write_bytes(original.read_bytes().replace(marker,b'[0 : _] => "Changed"'))
    modified=out/'modified'
    change=publish(modified,compiler,vm,overlay=override)
    require([p for p in before['modules'] if before['modules'][p]!=change['modules'][p]]==['Main.vt']
            and before['source']!=change['source'],'unrelated modules changed')
    second=direct_build(modified,compiler,vm)
    require(second['project']!=verified['project'],'edited rule not in generated image')
    sample=(R5/'examples/Echo.vt').read_bytes()
    normal,_=run(base/'single.elf',b'\x02'+sample,vm=vm,expect=b'OK')
    changed,_=run(modified/'single.elf',b'\x02'+sample,vm=vm,expect=b'Changed')
    positive,_=run(base/'single.elf',sample,vm=vm)
    _,control=run(modified/'single.elf',sample,vm=vm,expect=positive)
    shutil.copyfile(original,focus)
    restored=out/'restored'
    after=publish(restored,compiler,vm,overlay=override)
    require(before==after and (restored/'Verto.vt').read_bytes()==SOURCE.read_bytes(),'source restoration')
    dest=restored/'recovered.elf'
    recovered=compile_file(compiler,restored/'Verto.vt',dest,vm=vm)
    require(dest.read_bytes()==compiler.read_bytes(),'ELF restoration')
    result=dict(original=before,changed=change,restored=after,direct=verified,edited=second,
                recovered=recovered,control=control,request='02 + examples/Echo.vt',
                original_output=normal.decode(),changed_output=changed.decode())
    record(out/'publication.json',result)
    print('PASS two independent input paths, edit OK -> Changed, restore bytes',flush=True)
    return dict(initial=before['source'],edited=change['source'],restored=after['source'],
                initial_image=verified['project'],edited_image=second['project'],restored_image=recovered['elf'])


def flow(lines):
    blocks={}
    edges=defaultdict(set)
    calls=defaultdict(list)
    labels=[]
    current=None
    ended=True
    for row in lines:
        op,*args=row.split()
        if op=='at':
            label,=args
            require(label not in blocks,'duplicate control entry',label)
            if not ended:edges[current].add(label)
            current=label
            labels.append(current)
            blocks[current]=[]
            ended=False
            continue
        require(not ended,'unreachable operation',row)
        blocks[current].append(row)
        if op in ('call','go','branch'):
            target,=args
            edges[current].add(target)
            if op=='call':calls[current].append(target)
        if op=='request':
            service,ok,bad=args
            require(service in ('OpenRegion','GrowRegion','InputChunk','OutputChunk'),'unknown service',row)
            edges[current].update([ok,bad])
        ended=op in ('go','request','return','resume','enter','exit','start')
    require(ended and labels[0]=='RuntimeEntry','incomplete program')
    edges['Abort'].add('ServiceFailure')
    require(set().union(*edges.values())<=set(labels)|{'Abort'},'unresolved control edge')
    alloc=closure(['ClaimSlot'],edges)
    gc=closure(['Scan'],edges)
    opening=closure(['OpenDelay'],edges)
    require('ClaimSlot' not in gc and 'Scan' not in closure(['AllocationRetry'],edges),
            'recursive allocation or unbounded retry')
    require(all(op.split()[0] not in ('push','enter','start') for node in alloc
                for op in blocks.get(node,[])),'stack/guest dependency in collector')
    require(all(t=='PushRoot' for node in alloc for t in calls.get(node,[])) and
            not calls.get('PushRoot') and set(calls.get('Scan',[]))=={'PushRoot'},
            'unexpected allocation dependency')
    require(not any(calls.get(n) for n in opening) and blocks['OpenDelay'][0]=='push'
            and blocks['OpenDelay'][-1]=='enter','reader must suspend before entering guest')
    sources={name for name,targets in calls.items() if 'ClaimSlot' in targets}
    require(sources=={'InputNext','ConstructPair','PairWithTail','MakeSuspension'},'claim callers',sources)
    require(blocks['RuntimeEntry'][-1]=='request OpenRegion Refill AllocationFailure' and
            not calls.get('RuntimeEntry') and not calls.get('Refill'),'allocation before startup')
    require(blocks['FromFree'][:3]==['joint','save-old','read-link'] and
            blocks['Release'][:3]==['joint','write-link','return-head'],
            'retired the last reader too early')
    require(blocks['AllocationFailure']==['go Abort'] and blocks['BadReference']==['go Abort']
            and blocks['ServiceFailure']==['exit 1'] and blocks['Done']==['exit 0'],'error handlers')
    return dict(blocks=blocks,calls=dict(calls),edges={n:sorted(v) for n,v in edges.items()},
                allocator=sorted(alloc),collector=sorted(gc),force_prefix=sorted(opening),
                claim_callers=sorted(sources),total_labels=len(labels))


def runtime_graph(out,compiler,vm):
    out.mkdir(parents=True)
    info=publish(out,compiler,vm,overlay=ROOT/'tests/inspection')
    require([n for n,f in modules().items() if digest(f)!=info['modules'][n]]==['Main.vt'],
            'introspection changed an algorithm')
    cc=out/'inspect.elf'
    compiled=compile_file(compiler,out/'Verto.vt',cc,vm=vm)
    data,stats=run(cc,b'',vm=vm)
    (out/'steps.bin').write_bytes(data)
    rows=data.decode('ascii').split('|')
    require(rows.pop()=='','incomplete introspection')
    (out/'steps.txt').write_text('\n'.join(rows)+'\n')
    proof=flow(rows)
    # Sanity checks of the graph reader. Never execute a recursively
    # corrupted allocator and mistake an interpreter trap for rejection.
    bad=list(rows)
    bad.insert(bad.index('at Scan')+1,'call ClaimSlot')
    try:flow(bad)
    except ValueError as err:
        require('recursive allocation' in str(err),'wrong evidence control')
        counterexample=str(err)
    else:raise ValueError('accepted allocator recursion')
    record(out/'flow.json',dict(compiler=compiled,guest=stats,sha256=digest(data),
                                control=counterexample,**proof))
    with (out/'flow.dot').open('w') as file:
        print('digraph Runtime {',file=file)
        for caller,destinations in proof['edges'].items():
            for name in destinations:
                style='[color=blue]' if name in proof['calls'].get(caller,[]) else ''
                print(f'  "{caller}" -> "{name}" {style};',file=file)
        print('}',file=file)
    print('PASS Runtime graph',proof['total_labels'],'labels,',len(proof['collector']),
          'collector-reachable labels, no nested allocation',flush=True)
    return dict(labels=proof['total_labels'],claimants=proof['claim_callers'],
                collector=proof['collector'],entry=proof['force_prefix'],detection=counterexample)


def check(out,config,compiler,vm):
    out.mkdir(parents=True)
    report=dict(audit=verify_inventory(out,config))
    with ThreadPoolExecutor(2) as pool:
        flow_task=pool.submit(runtime_graph,out/'graph',compiler,vm)
        updated=pool.submit(same_source,out/'publication',compiler,vm)
        report.update(graph=flow_task.result(),publication=updated.result(),passed=True)
    record(out/'result.json',report)
    return report


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('variants',type=Path)
    ap.add_argument('--compiler',type=Path,default=RELEASE)
    ap.add_argument('--vm',type=Path,default=GUEST)
    args=ap.parse_args()
    check(args.out.resolve(),args.variants.resolve(),args.compiler.resolve(),args.vm.resolve())

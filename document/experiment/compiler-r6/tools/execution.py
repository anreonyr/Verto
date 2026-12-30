"""Confirm the pure parser and Core by observing the linked program, not its spelling."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess
import sys
from common import ROOT,R5,GUEST,RELEASE,SOURCE,SEED,compile_file,require,digest,record,run
from meter import observe,hits,BASE
from trajectory import counts
import core_diff
sys.path.append(str(R5/'tools'))
from core import static_labels,pretty

RULES=core_diff.RULES
LEGACY=['SeedRows','SitePart','CellPart','Triple']
RUNTIME=['RunStream','RuntimeSteps','LowerStep','OrderChanges','SelectChange','SelectTransfer',
         'AllocateSlot','ForceDelay','SweepArena','AttachPair','ColdStart','EntryTable']
PIPE=['CompilePacket','Endpoint','ProgramImage','HeaderLine','ReadRows','TreeText','TreeRows',
      'TreeTerm','UpdateFields','TreeCell','BuildStream','StreamImage','StateImage',
      'RV64I','Locate','Physical','CodeRange','Alphabet','Words','Mapped','ContentSource',
      'Realize','GuardWrites','ScheduleCopies','RetireCopy','Redirect','LowerRules','Assemble']
FIXTURES=['targets/Copy.vt','targets/Swap.vt','targets/Positions.vt','examples/Cells.vt',
          'tests/legacy-parts.vt','release/Verto.vt']


def probe(source):
    anchor=b'Image [entry, kit, runtime, [pc, labels, rev]]'
    require(source.count(anchor)==1 and b'ProbeBuckets' not in source,'unrecognized linker')
    start=source.index(b'=>',source.index(anchor))+2
    end=source.index(b'\n\n',start)
    original=source[start:end].strip()
    return (source[:start]+b' Append ['+original+b', ProbeBuckets labels]'+source[end:]
            +b'\n'+(ROOT/'tests/core/Symbols.vt').read_bytes())


def recover(out,compiler,source,vm):
    out.mkdir(exist_ok=True,parents=True)
    image=compiler.read_bytes()
    binary=out/'symbols.elf'
    src=source.read_bytes()
    generated=probe(src)
    (out/'instrumented.vt').write_bytes(generated)
    made=compile_file(compiler,generated,binary,vm=vm)
    extended,stats=run(binary,src,vm=vm)
    base,labels,aliases=static_labels(image,extended)
    require(base==BASE,'image base')
    tail=extended[len(image):]
    (out/'suffix.bin.gz').write_bytes(gzip.compress(tail,mtime=0))
    with (out/'symbols.tsv').open('w') as f:
        print('pc\trules\traw',file=f)
        for pc,keys in sorted(aliases.items()):
            print(pc,'|'.join(sorted(set(map(pretty,keys)))),'|'.join(k.hex() for k in keys),sep='\t',file=f)
    info=dict(collector=made,guest=stats,prefix_bytes=len(image),prefix_sha256=digest(image),
              suffix_sha256=digest(tail),names=len(labels),addresses=len(aliases))
    record(out/'map.json',info)
    print('PASS locator',len(labels),'labels for byte-identical prefix',digest(image),flush=True)
    return labels,aliases,info


def break_rule(out,compiler,vm):
    out.mkdir(exist_ok=True,parents=True)
    src=SOURCE.read_bytes()
    before=b'[[x], [y]] => [[x : y]]'
    after=b'[[x], [y]] => ~'
    require(src.count(before)==1,'Join changed')
    change=src.replace(before,after)
    mutant=out/'broken.elf'
    made=compile_file(compiler,change,mutant,vm=vm)
    results={}
    for name in ('targets/Copy.vt','targets/Swap.vt','examples/Echo.vt'):
        source=R5/name
        _,normal=run(compiler,source,vm=vm)
        bad,negative=run(mutant,source,vm=vm,status=1,expect=b'')
        results[name]=dict(source=digest(source),normal=normal,broken=negative)
    body=dict(compiler=made,rule='Join',before=before.decode(),after=after.decode(),tests=results)
    record(out/'negative.json',body)
    print('PASS broken Join prevents state and stream compilation',flush=True)
    return body


def prove(out,compiler,source,vm,instruments,allow_legacy,existing_self=None):
    labels,aliases,meta=recover(out,compiler,source,vm)
    report=dict(map=meta,traces={})
    tests=FIXTURES if allow_legacy else ['targets/Copy.vt','targets/Swap.vt','release/Verto.vt']
    for name in tests:
        master=name=='release/Verto.vt'
        opt_in=name=='tests/legacy-parts.vt'
        machine=name=='targets/Swap.vt'
        src=source if master else R5/name
        dest=out/Path(name).stem
        if master and existing_self:
            # The bootstrap accountant already ran this unmodified pair, both
            # normally and observed, retaining the entire PC histogram.
            dest=existing_self
            m=json.loads((dest/'run.json').read_bytes())
            require(m['input_sha256']==digest(source) and m['elf_sha256']==m['output_sha256']==digest(compiler)
                    and m['guest']==m['observed_guest'],'self trace mismatch')
        else:
            result,m=observe(compiler,src,dest,vm=vm,instruments=instruments,pcs=True,
                             expected=compiler.read_bytes() if master else None)
            require(result[:6]==b'\x7fELF\2\1','compiler result',name)
        histogram=counts(dest)
        require(sum(histogram)==m['steps'],'wrong PC total')
        entries={}
        for rule in RULES+LEGACY+RUNTIME+PIPE+['AlignCode','AlignStream']:
            key=rule.encode()
            if key not in labels:
                require(rule in LEGACY and not allow_legacy,'missing active rule',rule)
                continue
            pc=labels[key]
            entries[rule]=dict(pc=pc,visits=histogram[(pc-BASE)//4],aliases=[pretty(k) for k in aliases[pc]])
        on=lambda key: bool(entries.get(key,{}).get('visits'))
        require(all(on(r) for r in RULES+['ReadRows','CompilePacket','ProgramImage']),
                'Core did not run',name)
        require(all(on(r)==opt_in for r in LEGACY) and on('TreeText')!=opt_in,
                'parser dispatch',name)
        require(all(on(r)!=machine for r in RUNTIME+['BuildStream','AlignStream'])
                and on('StateImage')==on('AlignCode')==machine,'stream/state isolation',name)
        if master:
            require(m['collections']>0 and m['reused'] and m['published'] and m['generations_read_after_gc'],
                    'inactive compiler runtime')
        event=dict(source=digest(src),output=m['output_sha256'],guest=m['guest'],
                   total=sum(histogram),entries=entries,pc_sha256=m['pc_sha256'],
                   dialect='explicit v1' if opt_in else 'v2',target='state' if machine else 'stream')
        report['traces'][name]=event
        print('PASS',name,'v1 enabled' if allow_legacy else 'v2 only',
              'Core',*(entries[k]['visits'] for k in RULES),'TreeText',entries['TreeText']['visits'],flush=True)
    record(out/'coverage.json',report)
    return report


def pure_cases(out,cc,stable,vm):
    # The unmodified r5 corpus defines two explicit v1 positives.
    import runpy
    original=sys.argv
    try:
        sys.argv=['frontend.py',str(vm),str(cc)]
        frontend=runpy.run_path(str(R5/'tests/frontend.py'))
    finally:
        sys.argv=original
    out.mkdir(exist_ok=True,parents=True)
    report=dict(positive={},negative={},parity={},opt_in={})
    binary=out/'case.elf'
    cases=[]
    for name,(src,runs) in frontend['positive'].items():
        if src.partition(b'\n')[2].startswith(b'//%v1'):
            cases.append((name,src,runs))
            continue
        row=compile_file(cc,src,binary,vm=vm)
        row['runs']=[]
        for data,expect in runs.items():
            actual,stats=run(binary,data,status=int(expect is None),expect=expect or b'',vm=vm)
            row['runs'].append(dict(input=digest(data),expected=(expect or b'').hex(),
                                   result=actual.hex(),guest=stats))
        report['positive'][name]=row
    for name,(text,control,marker) in frontend['negative'].items():
        _,stats=run(cc,text,status=1,expect=b'',vm=vm)
        require(control in report['positive'] and (marker is None or stats['marker']==marker),
                'closed rejection',name,marker,stats)
        report['negative'][name]=dict(sha256=digest(text),control=control,guest=stats)
    frontend['v2_characters'](binary)
    legacy=(R5/'tests/legacy-parts.vt').read_bytes()
    require(len(cases)==2,'unexpected explicit legacy case count')
    cases.extend([('projection-lf',legacy,{b'':b'A'}),
                  ('projection-crlf',legacy.replace(b'\n',b'\r\n'),{b'':b'A'})])
    for key,text,runs in cases:
        _,reject=run(cc,text,vm=vm,status=1,expect=b'')
        positive=compile_file(stable,text,binary,vm=vm)
        executions=[]
        for data,want in runs.items():
            _,stats=run(binary,data,vm=vm,expect=want)
            executions.append(dict(input=data.hex(),output=want.hex(),stats=stats))
        report['opt_in'][key]=dict(text=digest(text),enabled=positive,closed=reject,runs=executions)
    # Disabled dispatch must leave every pure example's emitted program
    # unchanged, including the intended static-conflict pair.
    files=[f for sub in ['examples','targets','rules'] for f in sorted((R5/sub).rglob('*.vt'))]
    files += [R5/'tree/Maze.vt',ROOT/'tools/Publish.vt',ROOT/'tools/Migrate.vt']
    files += sorted((ROOT/'tests/runtime').glob('*.vt'))
    for file in files:
        key=file.relative_to(ROOT).as_posix()
        require(not file.read_bytes().partition(b'\n')[2].startswith(b'//%v1'),'unexpected file',key)
        conflict=file.stem in ('conflict','conflict_reverse')
        std,first=run(stable,file,vm=vm,status=int(conflict))
        result,second=run(cc,file,vm=vm,expect=std,status=int(conflict))
        require((not std if conflict else std[:4]==b'\x7fELF') and first['marker']==second['marker'],
                'unexpected branch',key)
        report['parity'][key]=dict(source=digest(file),program=digest(result),enabled=first,closed=second)
    require(len(report['positive'])==51 and len(report['negative'])==44,'frontend changed')
    record(out/'dialect.json',report)
    print('PASS closed v2 dispatch',len(files),'byte comparisons, 51 positive, 44 negative, '
          '4 explicit v1 controls',flush=True)
    return {k:len(v) for k,v in report.items()}


def verify(out,config,compiler=RELEASE,vm=GUEST,instruments=ROOT/'build',seed=SEED,existing_self=None,jobs=2):
    out.mkdir(parents=True)
    cc=config/'v2/g3.elf'
    closed=config/'v2/Verto.vt'
    core_diff.blocks(closed.read_bytes())
    require(cc.read_bytes()==(config/'v2/g2.elf').read_bytes()!=compiler.read_bytes(),
            'wrong v2-only fixed point')
    with ThreadPoolExecutor(jobs) as pool:
        a=pool.submit(prove,out/'production',compiler,SOURCE,vm,instruments,True,existing_self)
        b=pool.submit(prove,out/'v2',cc,closed,vm,instruments,False)
        c=pool.submit(break_rule,out/'mutation',compiler,vm)
        d=pool.submit(core_diff.verify,compiler,SOURCE.read_bytes(),out/'diff',vm,seed)
        e=pool.submit(pure_cases,out/'cases',cc,compiler,vm)
        obj=dict(passed=True,production=a.result()['map'],closed=b.result()['map'],
                 disabled_compare=e.result(),control=c.result(),counts=d.result())
    record(out/'result.json',obj)
    return obj


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('config',type=Path)
    ap.add_argument('--compiler',type=Path,default=RELEASE)
    ap.add_argument('--vm',type=Path,default=GUEST)
    ap.add_argument('--instruments',type=Path,default=ROOT/'build')
    ap.add_argument('--seed',type=Path,default=SEED)
    ap.add_argument('--existing-self',type=Path)
    ap.add_argument('--jobs',type=int,default=2)
    a=ap.parse_args()
    verify(a.out.resolve(),a.config.resolve(),a.compiler.resolve(),a.vm.resolve(),a.instruments.resolve(),
           a.seed.resolve(),a.existing_self,a.jobs)

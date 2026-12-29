"""Compare execution, error boundaries and diagnostics on original historical sources."""
import argparse
import importlib.util
import json
import subprocess
from pathlib import Path
from collections import Counter
from common import ROOT, R5, RELEASE, GUEST, FLAGS, record, digest, require, run


def internal_path(vm,elf,inp,stats):
    p=subprocess.run([vm,elf],input=inp,capture_output=True,timeout=120)
    require(p.returncode==1 and not p.stdout,'expected a failed program')
    path,log=p.stderr.splitlines()
    path=json.loads(path)
    require(json.loads(log)==stats and ((path[-1]>>8)&255)==stats['marker'],
            'marker observation changed behavior')
    return path


def marked(data):
    header, sep, text = data.partition(b'\n')
    return header + sep + b'//%v1\n' + text if sep else data


def compat():
    cases = R5/'work/tests'
    load = lambda key: json.loads((cases/(key+'.json')).read_bytes())
    for path in sorted(cases.glob('*.vt')):
        tests = [(x.encode('latin1'), int(y is None), (y or '').encode('latin1'), None)
                 for x,y in load(path.stem)]
        yield path.name, path.read_text(), True, None, tests
    for name,src in load('Reject').items():
        yield name, src, False, None, []
    for kind in ['Lines','Declarations']:
        for row in load(kind):
            name, src = row[:2]
            expected = row[2] if len(row)==3 else None
            if isinstance(expected,str):
                value = expected.encode('latin1')
                yield name,src,True,None,[(b'X' if kind=='Lines' else b'',0,value,None)]
            else:
                yield name,src,False,expected,[]
    for item in load('Check'):
        yield item['name'],item['source']+'\n',True,None,[
            (b'',item['rc'],item['expected'].encode('latin1'),item['marker'])]


def historical():
    # Import the frozen corpus and its input generators, never its ELF-equality assumption.
    spec=importlib.util.spec_from_file_location('v15_history',R5/'tests/history.py')
    import sys
    args=sys.argv
    try:
        sys.argv=['history.py',str(GUEST),str(RELEASE)]
        old=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
    finally:
        sys.argv=args
    sources=old.load('Inputs')
    programs=[(name,src,old.depth(name,sizes)) for name,src,sizes in old.load('Depth')]
    programs.append(('Numeral',sources['Verto-Functional-Direct.vt'],old.direct()))
    programs.append(('Extra',sources['Extra'],((x,None) for x in old.extra())))
    for name,src,tests in programs:
        yield name,src,True,None,[(x,int(y is None) if name!='Extra' else None,y or b'',None)
                                 for x,y in tests]


def compare(group,compiler,vm,out):
    out.mkdir(parents=True,exist_ok=True)
    legacy=R5/('work/Verto.elf' if group=='compat' else 'baseline/Verto.elf')
    before=out/'prior.elf'
    after=out/'current.elf'
    report=dict(prior=digest(legacy),current=digest(compiler),group=group,cases=[])
    totals=Counter()
    peek=out/'pointer-observer'
    subprocess.run(['gcc',*FLAGS,'-DMARKER_PATH',ROOT/'tools/Guest.c','-o',peek],check=True)
    for name,source,accept,diagnostic,tests in (compat() if group=='compat' else historical()):
        data=source.encode('latin1')
        original,old=run(legacy,data,vm=vm,status=int(not accept))
        changed,new=run(compiler,marked(data),vm=vm,status=int(not accept))
        entry=dict(name=name,original=digest(data),explicit_v1=digest(marked(data)),
                   prior_image=digest(original),current_image=digest(changed),identical=original==changed,
                   accepted=accept,marker=diagnostic,prior=old,current=new,runs=[])
        report['cases'].append(entry)
        require(new['marker']==old['marker'] and (diagnostic is None or new['marker']==diagnostic),
                name,'compiler marker',new,old)
        if not accept:
            totals['rejected']+=1
            require(not original and not changed,name,'partial compile')
            continue
        totals['accepted']+=1
        totals['different_images']+=int(original!=changed)
        require(tests and changed[:6]==original[:6]==b'\x7fELF\x02\x01',name)
        before.write_bytes(original)
        after.write_bytes(changed)
        for inp,status,expected,marker in tests:
            ref,a=run(before,inp,vm=vm,status=status)
            got,b=run(after,inp,vm=vm,status=a['status'])
            totals['executions']+=1
            result=dict(input_bytes=len(inp),input_sha256=digest(inp),output_bytes=len(got),
                        expected_sha256=digest(ref),actual_sha256=digest(got),
                        expected_status=a['status'],expected_marker=marker,prior=a,current=b)
            entry['runs'].append(result)
            require(got==ref and (status is None or got==expected)
                    and (not b['status'] or not got),name,len(inp),ref[:90],got[:90],a,b)
            require(marker is None or b['marker']==marker,name,len(inp),'required marker',marker,b)
            if a['marker']!=b['marker']:
                totals['uncontracted_marker_differences']+=1
                print('Unspecified marker',name,len(inp),a['marker'],b['marker'],flush=True)
                # A marker with no source error object is incidental only
                # if both subjects really are Nil and the old observer
                # read a heap pointer from the borrowed traversal path.
                p=internal_path(peek,before,inp,a)
                q=internal_path(peek,after,inp,b)
                result.update(prior_marker_path=p,current_marker_path=q)
                require(marker is None and p[0]==q[0]==0x2000040 and
                        0x10000000<=p[-1]<0x10000000+a['heap'] and
                        q[1:]==[0,0,0,0],name,'non-incidental marker discrepancy',p,q)
        if group=='history':
            print('PASS',name,len(tests),'executions',flush=True)
    if group=='history':
        require(totals['accepted']==12 and totals['executions']==129,totals)
    else:
        require(totals['accepted']==101 and totals['rejected']==46,totals)
    report['totals']=dict(totals)
    record(out/'report.json',report)
    print('PASS',group,dict(totals),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('group',choices=['compat','history'])
    ap.add_argument('out',type=Path)
    ap.add_argument('--compiler',type=Path,default=RELEASE)
    ap.add_argument('--vm',type=Path,default=GUEST)
    a=ap.parse_args()
    compare(a.group,a.compiler,a.vm,a.out)

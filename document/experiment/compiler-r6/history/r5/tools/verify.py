#!/usr/bin/env python3
"""One-command verification, with each independent check's full stdout and stderr."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
from threading import Lock
import time

from core import FLAGS, ROOT, digest


def verify(args):
    os.chdir(ROOT)
    Path('build').mkdir(exist_ok=True)
    if args.out:
        out=args.out.resolve()
        out.mkdir(parents=True)
    else:
        out=Path(tempfile.mkdtemp(prefix='verify-',dir='build')).resolve()
    logs=out/'logs'
    logs.mkdir()
    tmp=out/'temp'
    tmp.mkdir()
    os.environ.update(PYTHONDONTWRITEBYTECODE='1', TMPDIR=str(tmp))
    if args.replay:
        seeds=json.loads(args.replay.read_bytes())['seeds']
    else:
        seeds={key:43+secrets.randbelow(2**53-43) for key in ['machine','platform','trees']}
    guest=out/'guest'
    python=sys.executable
    cc='release/Verto.elf'
    details=dict(source_sha256=digest(Path('release/Verto.vt').read_bytes()),
                 compiler_sha256=digest(Path(cc).read_bytes()),seeds=seeds,
                 profile='core' if args.core_only else 'full',checks={},passed=False)
    start=time.monotonic()
    print('Verification directory',out,flush=True)
    lock=Lock()

    def save():
        details['elapsed_seconds']=round(time.monotonic()-start,3)
        (logs/'summary.json').write_text(json.dumps(details,ensure_ascii=False,indent=2)+'\n')

    def check(name,*cmd,cwd=ROOT):
        t=time.monotonic()
        argv=[str(x) for x in cmd]
        with (logs/(name+'.log')).open('wb') as stream:
            process=subprocess.run(argv,cwd=cwd,stdout=stream,stderr=subprocess.STDOUT)
        secs=round(time.monotonic()-t,3)
        readable=shlex.join(argv).replace(str(out),'$RUN').replace(str(ROOT),'$ROOT')
        with lock:
            if name in details['checks']:
                raise ValueError('duplicate check '+name)
            details['checks'][name]=dict(exit=process.returncode,seconds=secs,command=readable,
                                         cwd=str(Path(cwd).relative_to(ROOT)),log=name+'.log')
            save()
        if process.returncode:
            tail=(logs/(name+'.log')).read_bytes()[-1600:].decode(errors='replace')
            raise ValueError(f'FAIL {name}\n{tail}')
        print('PASS',name,secs,'seconds',flush=True)

    def bootstrap():
        chain=out/'chain'
        check('rebuild','sh','release/rebuild.sh',chain)
        check('measure',python,'tools/measure.py',chain,'--report',logs/'bootstrap.json',
              '--raw',logs/'allocation','--jobs',args.measure_jobs)
        check('bootstrap-independent',python,'accept/bootstrap.py','release','--seed',chain/'pages.elf',
              '--out',out/'fixed','--timeout','480')
        [boot]=(out/'fixed').glob('*/report.json')
        shutil.copyfile(boot,logs/'fixed-point.json')

    def history():
        options=[] if args.core_only else ['--tests','--jobs','2']
        check('v15-original',python,'baseline/check/Verify.py',*options)
        check('history',python,'tests/history.py',guest,cc)

    def programs():
        check('tree-reference',python,'accept/tree_reference.py')
        check('machine-reference',python,'accept/machine_cases.py','--self-test')
        check('rules','sh','rules/test.sh',cc)
        for name in ['structures','tree_shapes','relations']:
            check(name,python,'accept/'+name+'.py',guest,cc)
        for directory in ['rules','targets']:
            check('positions-'+directory,python,'accept/positions.py',guest,cc,directory+'/Positions.vt')
        check('frontend',python,'tests/frontend.py',guest,cc)
        check('trees',python,'tests/trees.py',guest,cc,'--seed',seeds['trees'])
        for directory in ['tree','targets']:
            check('maze-'+directory,python,'accept/maze.py',guest,cc,directory+'/Maze.vt')
        check('decoder',python,'tests/rvstate_test.py',guest,cc,'--rounds','128','--report',logs/'decoder.json')
        check('machine',python,'tests/machine.py',guest,cc,'--report',logs/'machine.json',
              '--rounds','128','--seed',seeds['machine'])
        check('platform',python,'tests/state_cases.py',guest,cc,'--report',logs/'platform.json',
              '--rounds','64','--seed',seeds['platform'])
        check('mixed',python,'tests/mixed.py',guest,cc)
        check('core',python,'tools/core.py',guest,out/'core','--report',logs/'core.json','--symbols',logs/'symbols.tsv')
        check('compat',python,'accept/compat.py',guest,cc)
        check('legacy',python,'accept/legacy_suite.py',guest,cc)

    if (ROOT/'DELIVERY.sha256').exists():
        check('delivery','sha256sum','--quiet','-c','DELIVERY.sha256')
    check('handoff','sha256sum','--quiet','-c','HANDOFF.sha256')
    check('baseline','sha256sum','--quiet','-c','SHA256SUMS',cwd=ROOT/'baseline')
    check('guest','gcc',*FLAGS,'-Wall','-Wextra','work/Guest.c','-o',guest)
    if not args.core_only and not shutil.which('node'):
        raise RuntimeError('Full historical tests need Node.js 24. Use --core-only to skip Node replay.')
    issues=[]
    with ThreadPoolExecutor(max_workers=3) as executor:
        for done in as_completed([executor.submit(f) for f in (bootstrap,programs,history)]):
            try:
                done.result()
            except Exception as error:
                issues.append(str(error))
                print(error,file=sys.stderr,flush=True)
    details['passed']=not issues
    if issues:
        details['errors']=issues
    save()
    print('FAIL' if issues else 'PASS', details['profile'],len(details['checks']),'checks in',
          details['elapsed_seconds'],'seconds. Results in',logs,flush=True)
    return int(bool(issues))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,help='new run directory, must not already exist')
    ap.add_argument('--replay',type=Path,help='reuse only the random seeds from an earlier summary.json')
    ap.add_argument('--measure-jobs',type=int,choices=[1,2,3,4],default=1)
    ap.add_argument('--core-only',action='store_true',help='omit the historical Node.js run on the untouched v15 seed')
    sys.exit(verify(ap.parse_args()))


if __name__=='__main__':
    main()

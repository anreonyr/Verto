"""Observe Core argument demand in both entry points.

    python3 -B observe.py OLD [NEW] > observations.json

On OLD, check the independent value controls. On NEW, also require the
demand oracle. --report leaves discrepancies in JSON and returns success.
Only probes containing recursion use a temporary, instruction-capped copy
of the project's runner. Neither checkout is modified.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

LIMIT = 8_000_000
FAIL = 'reject'
FUEL = 'limit'
COMMON = 'Probe 1 => 11\nProbe 2 => Spin 2\nSpin x => Spin x\n'

# Each * is replaced by Probe 1 (11), Probe 0 (no matching clause)
# and Probe 2 (nonterminating). Keep those definitions identical in all
# three variants. A forced failure aborts, unlike a value that mismatches
# an ordinary test and therefore permits the next clause.
CASES = [
    # Name, forced, value control, expression, definitions
    ('wildcard', False, [3], 'Drop *', 'Drop _ => (3)'),
    ('unused name', False, [3], 'Drop *', 'Drop x => (3)'),
    ('returned name', True, [11], 'Keep *', 'Keep x => (x)'),
    ('twice', True, [11,11], 'Keep *', 'Keep x => (x,x)'),
    ('first match', False, [3], 'Pick *', 'Pick _ => (3)\nPick 11 => (4)'),
    ('test before fallback', True, [4], 'Pick *', 'Pick 11 => (4)\nPick _ => (3)'),
    ('ordinary mismatch', True, [3], 'Pick *', 'Pick 12 => (4)\nPick _ => (3)'),
    ('empty test', True, [3], 'Pick *', 'Pick () => (4)\nPick _ => (3)'),
    ('pair test', True, [3], 'Pick *', 'Pick (_ : _) => (4)\nPick _ => (3)'),
    ('left ignored', False, [7], 'Right (*,7)', 'Right (_,y) => (y)'),
    ('right ignored', False, [7], 'Left (7,*)', 'Left (x,_) => (x)'),
    ('named field', False, [7], 'Left (7,*)', 'Left (x,y) => (x)'),
    ('tail ignored', False, [7], 'First (7 : *)', 'First (x : _) => (x)'),
    ('tail tested', True, [7], 'First (7 : *)', 'First (x) => (x)\nFirst _ => (7)'),
    ('retry before second field', False, [9], 'Pick (1,*)',
     'Pick (0,11) => (8)\nPick (1,_) => (9)'),
    ('retry after second field', True, [8], 'Pick (0,*)',
     'Pick (0,11) => (8)\nPick _ => (9)'),
    ('forward drop', False, [7], 'Relay *', 'Relay x => Drop x\nDrop _ => (7)'),
    ('forward force', True, [11], 'Relay *', 'Relay x => Keep x\nKeep y => (y)'),
    ('returned pair', False, [7], 'First Pair *',
     'Pair x => (7,x)\nFirst (a,b) => (a)'),
    ('constructor field', False, [7], 'Read Tag (*,7)',
     'Read (?Tag,_,x) => (x)\nDeclare () => !Tag'),
    ('nested field', False, [7], 'Read ((*,7),8)', 'Read ((_,x),_) => (x)'),
    ('nested output', True, [11], 'Read ((*,7),8)', 'Read ((x,_),_) => (x)'),
    ('nested alias', False, [7], 'Read ((*,7),8)',
     'Read (pair :: (_,x),_) => Right pair\nRight (_,y) => (y)'),
    ('overwrite', False, [7,8], 'Edit (*,8)', 'Edit s :: (x,y) => s{x => 7}'),
    ('copy original', True, [7,11], 'Edit (*,8)', 'Edit s :: (x,y) => s{x => 7,y => x}'),
    ('same form', True, [7], 'Same (*,11)', 'Same (#x,#x) => (7)\nSame _ => (8)'),
    ('different form', True, [8], 'Same (*,12)', 'Same (#x,#x) => (7)\nSame _ => (8)'),
    ('project leaves', True, [7], 'Second (*,7)', 'Second #(_,x) => (x)'),
    ('unused pair before form', False, [7], 'Pick (*,(11,7))',
     'Pick (_,#(_,x)) => (x)'),
    ('recursion skips', False, [7], 'Walk ((1,1,1),*)',
     'Walk ((),_) => (7)\nWalk ((_ : xs),y) => Walk (xs,y)'),
    ('recursion needs', True, [11], 'Walk ((1,1,1),*)',
     'Walk ((),x) => (x)\nWalk ((_ : xs),y) => Walk (xs,y)'),
]

def programs():
    for name, forced, good, body, clauses in CASES:
        for mode, suffix, expected in [('value', '1', good), ('miss', '0', FAIL), ('loop', '2', FUEL)]:
            expr = body.replace('*', 'Probe '+suffix)
            source = 'Main () => '+expr+'\n'+clauses+'\n'+COMMON
            yield name, mode, source, [(b'', expected if forced else good)]
    yield 'original witness','miss',(
        'Main () => Discard Middle Inner 0\nInner 0 => 1\nMiddle 2 => 9\nDiscard _ => (3)\n'), [(b'', [3])]
    # Two different requests against each *same* native ELF. Evaluate
    # the default selector twice, once per branch, so both also have an
    # interpreter witness even though interpret.elf uses the empty input.
    for mode, suffix, demanded in [('value','1',[11]),('miss','0',FAIL),('loop','2',FUEL)]:
        for default in (0,1):
            source = (f'Main () => Run {default}\nMain (n) => Run n\n'
                      f'Run n => Pick (n,Probe {suffix},7)\n'
                      'Pick (0,x,_) => (x)\nPick (1,_,y) => (y)\n'+COMMON)
            yield f'dynamic {default}',mode,source,[(b'', [demanded,[7]][default]),
                                                      (b'\x00',demanded),(b'\x01',[7])]

def capped(root, directory):
    """Change only the fuel check. A host timeout is always an error."""
    code = (root/'tool/run.c').read_text()
    marker = '  for (;;) {\n    if ((pc & 3)'
    assert code.count(marker)==1
    code = code.replace(marker, '  for (;;) {\n    if (n == %d) stop("observe-limit");\n    if ((pc & 3)' % LIMIT)
    binary = directory/'run-limited'
    subprocess.run(['cc','-std=c11','-O3','-Wall','-Wextra','-Werror','-x','c','-','-o',binary],
                   input=code.encode(),check=True)
    return binary

def execute(runner, image, data, kind):
    p = subprocess.run([runner,image],input=data,capture_output=True,timeout=60)
    if (p.returncode==111 and p.stderr.startswith(b'FAIL observe-limit ') and
            f' n={LIMIT} '.encode() in p.stderr):
        assert kind!='compile' and not p.stdout, (kind,p.stdout[:50])
        return dict(out=FUEL,steps=LIMIT)
    assert p.returncode in (0,1), (image,p.returncode,p.stderr[-512:])
    stats = {k.decode():int(v) for k,v in re.findall(rb'(steps|heap|stack)=(\d+)',p.stderr)}
    assert len(stats)==3
    if kind=='compile':
        assert p.returncode==0 and p.stdout.startswith(b'\x7fELF'), (data,p.stderr[-300:])
        return dict(elf=len(p.stdout),sha=sha256(p.stdout).hexdigest(),**stats),p.stdout
    if p.returncode:
        assert not p.stdout, (kind,p.stdout[:50])
        return dict(out=FAIL,**stats)
    value = list(map(int,p.stdout.splitlines())) if kind=='interpret' else list(p.stdout)
    return dict(out=value,**stats)

def run(root,rows,key):
    counts=Counter()
    with TemporaryDirectory() as tmp:
        directory=Path(tmp)
        normal=root/'build/run'
        fuel=capped(root,directory)
        image=directory/'probe.elf'
        for row in rows:
            source=row['source'].encode()
            runner=fuel if row['mode']=='loop' else normal
            compile_stats,blob=execute(normal,root/'build/core.elf',b'\n'+source,'compile')
            image.write_bytes(blob)
            interp=execute(runner,root/'build/interpret.elf',source,'interpret')
            native=[execute(runner,image,bytes.fromhex(t['input']),'native') for t in row['tests']]
            actual=[interp['out']]+[r['out'] for r in native]
            expected=[row['tests'][0]['want']]+[t['want'] for t in row['tests']]
            row[key]=dict(compile=compile_stats,interpret=interp,native=native,
                          agrees=actual[0]==actual[1],matches=actual==expected)
            counts['programs']+=1
            counts['entry_disagreements']+=int(actual[0]!=actual[1])
            counts['oracle_disagreements']+=int(actual!=expected)
            counts[row['mode']+'_errors']+=int(actual!=expected)
            if actual!=expected and (key=='after' or row['mode']=='value'):
                print(key,row['case'],row['mode'],actual,'wanted',expected,file=sys.stderr)
    return dict(counts)

def main():
    if not __debug__:
        raise RuntimeError('Keep assertions enabled')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old',type=Path)
    parser.add_argument('new',nargs='?',type=Path)
    parser.add_argument('--report',action='store_true')
    opts=parser.parse_args()
    rows=[dict(case=name,mode=mode,source=source,tests=[dict(input=b.hex(),want=w) for b,w in tests])
          for name,mode,source,tests in programs()]
    results=dict(limit=LIMIT,rows=rows)
    results['before']=run(opts.old.resolve(),rows,'before')
    if opts.new:results['after']=run(opts.new.resolve(),rows,'after')
    print(json.dumps(results,indent=2))
    print({k:results[k] for k in ('before','after') if k in results},file=sys.stderr)
    assert not results['before']['value_errors']
    if opts.new and not opts.report:
        assert not results['after']['oracle_disagreements']

if __name__=='__main__':main()

"""Separate the producer of a delayed PC, its reader, and the rule it opens.

Instrument only a temporary Guest.c. Each read is paired with its matching
restore, even when a different delay opens in between. A separate snapshot
checks every outstanding reader against the actual saved stack words.
"""
import argparse
from bisect import bisect_left
from collections import Counter
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from common import FLAGS, RELEASE, ROOT, SOURCE, digest, record, require, run
from meter import BASE, directory, neutral_env

# Locate supplies the phase name (Machine or Gate). Measure can open a
# cursor inherited from Machine, so report both origin and joint depth.
CURSORS = {'NextPC', 'AdvanceData', 'MorePC', 'Addresses', 'RepeatPC', 'DataPackets', 'SkipPackets', 'OffsetPC'}
CONTEXTS = {'Locate', 'MarkRows', 'Measure', 'MeasureRows'}


def instrument(tmp, meta, entries, at):
    pcs, regs = meta['pc'], meta['registers']
    watch = ''.join(f'    watched[{pc}/4]=1;\n' for pc in entries)
    listeners = list(entries) + [pcs[k] for k in ('NewSuspension', 'OpenDelay', 'RestoreDelay')]
    watch += ''.join(f'    hooks[{(pc-BASE)//4}]=1;\n' for pc in listeners)
    # SuspendReader writes five words. The final two are ReaderReturn and
    # CurrentValue. RestoreDelay pops that same block before resuming.
    probe = f"""
static unsigned char watched[(BASE+MAX_IMAGE)/4], hooks[MAX_IMAGE/4];
static struct reader {{ uint32_t stack, resume, slot, rule; }} frames[1<<18];
static unsigned depth;
static FILE *events;
static void report(uint32_t pc,uint64_t step,uint64_t *r) {{
    uint32_t sp=r[{regs['StackTop']}], ret=r[{regs['ReaderReturn']}];
    if(step=={at}) {{
        fprintf(events,"P %u %u\\n",depth,sp-STACK);
        for(unsigned j=0;j<depth;j++) {{
            struct reader f=frames[j];
            if(f.stack+40>sp || u64(memory(f.stack+24,0))!=f.resume ||
               u64(memory(f.stack+32,0))!=f.slot) fail("bad saved reader");
            fprintf(events,"F %u %u\\n",f.resume,f.rule);
        }}
    }}
    if(watched[pc/4]) fprintf(events,"E %u\\n",pc);
    if(pc=={pcs['NewSuspension']} || pc=={pcs['OpenDelay']}) {{
        int new_slot=pc=={pcs['NewSuspension']};
        uint32_t slot=new_slot?r[{regs['ClaimedSlot']}]:r[{regs['CurrentValue']}];
        uint64_t rule=u64(memory(new_slot?ret:slot+{meta['tail']},0));
        if(rule<BASE || rule>=BASE+MAX_IMAGE || rule%4) fail("bad rule PC");
        if(!new_slot) {{
            if(depth==sizeof(frames)/sizeof(*frames)) fail("trace overflow");
            frames[depth++]=(struct reader){{sp,ret,slot,rule}};
        }}
        if(watched[rule/4])
            fprintf(events,"%c %u %u %lu %u %lu\\n",new_slot?'N':'O',slot,ret,rule,depth,step);
    }} else if(pc=={pcs['RestoreDelay']}) {{
        if(!depth || frames[depth-1].stack+40!=sp) fail("reader imbalance");
        if(watched[frames[--depth].rule/4]) fprintf(events,"R %u\\n",depth+1);
    }}
}}
"""
    src = (ROOT/'tools/Guest.c').read_text()
    for old, prefix in [('int main(int argc', probe),
                        ('    signal(SIGPIPE,SIG_IGN);', watch+'    events=fopen(getenv("DUMP"),"w"); if(!events) fail("trace");\n'),
                        ('OBSERVE_PC();', f'if(unlikely(hooks[i] || steps=={at})) report(BASE+4*i,steps,r); '),
                        ('        return (int)status;', '        if(depth || fclose(events)) fail("incomplete trace");\n')]:
        require(src.count(old) == 1, 'probe anchor changed', old)
        src = src.replace(old, prefix+old)
    path, vm = tmp/'trace.c', tmp/'trace'
    path.write_text(src)
    subprocess.run(['gcc', *FLAGS, path, '-o', vm], check=True)
    return vm


def summarize(path, names, stats):
    starts = sorted(names)
    arms = [p for p in starts if names[p] == 'NextPC']
    require(len(arms) == 3, 'expected three NextPC alternatives')

    def caller(pc):
        index = bisect_left(starts, pc)-1
        return names[starts[index]] if index >= 0 else 'runtime'

    pending, active, groups = {}, [], {}
    readers, targets, entries = Counter(), Counter(), Counter()
    peak = {}
    combined, nesting = dict(maximum=0), 0

    def snapshot():
        positions = {}
        for _, phase, rule in active:
            if rule in CURSORS:
                positions.setdefault(phase, Counter())[rule] += 1
        return positions

    with path.open() as stream:
        for line in stream:
            kind, *fields = line.split()
            if kind == 'E':
                pc = int(fields[0])
                entries[pc] += 1
                if pc in arms:
                    require(active and active[-1][2] == 'NextPC', 'unattributed NextPC')
                    groups[active[-1][1]]['next_arms'][arms.index(pc)] += 1
            elif kind == 'P':
                depth, stack = map(int, fields)
                require(not peak and stack == stats['stack'], 'wrong stack snapshot')
                peak = dict(step=stats['stack_at_step'], stack=stack, readers=depth, cursors=snapshot())
            elif kind == 'F':
                resume, rule = map(int, fields)
                readers[caller(resume)] += 1
                targets[names.get(rule, 'runtime')] += 1
            elif kind == 'R':
                depth, group, target = active.pop()
                require(depth == int(fields[0]), 'out of order restore')
                if target in CURSORS:
                    nesting -= 1
                    groups[group]['active'][target] -= 1
            else:
                slot, ret, pc, depth, step = map(int, fields)
                who, target = caller(ret), names[pc]
                if kind == 'N':
                    # Locate may have returned before AdvanceData starts.
                    # Propagate the original invocation through nested work.
                    group = 'Measure' if who == 'MeasureRows' else who
                    if active and (who in CURSORS or who in ('Locate', 'MarkRows')):
                        group = active[-1][1]
                    pending[slot] = (group, target)
                    if target in CURSORS:
                        if group not in groups:
                            groups[group] = dict(created=Counter(), opened=Counter(), active=Counter(), next_arms=[0]*3,
                                                 maximum=0, by_target=Counter(), chains=0, at_max=0)
                        counts = groups[group]
                        counts['created'][f'{who}@{ret} -> {target}'] += 1
                else:
                    group, saved = pending.pop(slot)
                    require(kind == 'O' and saved == target, 'unmatched delay')
                    active.append((depth, group, target))
                    if target in CONTEXTS:
                        continue
                    nesting += 1
                    if nesting > combined['maximum']:
                        combined.update(maximum=nesting, deepest=step, outstanding=snapshot())
                    counts = groups[group]
                    counts['opened'][f'{who} -> {target}'] += 1
                    counts['active'][target] += 1
                    counts['by_target'][target] = max(counts['by_target'][target], counts['active'][target])
                    level = sum(counts['active'].values())
                    if level == 1:
                        counts['chains'] += 1
                        counts['start'] = step
                    if level > counts['maximum']:
                        counts.update(maximum=level, first=counts['start'], deepest=step,
                                      outstanding=+counts['active'], at_max=0)
                    if level == counts['maximum']:
                        counts['at_max'] += 1
    require(not active and not nesting and peak and peak['readers'] == sum(readers.values()), 'incomplete read trace')
    for rule in CURSORS:
        require(targets[rule] == sum(c[rule] for c in peak['cursors'].values()), 'wrong position snapshot')
    for counts in groups.values():
        require(not any(counts.pop('active').values()), 'pending reader')
        # Each NextPC starts with the low limb. A carry then tries the
        # second and possibly the third alternative in the same invocation.
        low, middle, high = counts['next_arms']
        opened = sum(v for k, v in counts['opened'].items() if k.endswith(' -> NextPC'))
        require(opened == low >= middle >= high, 'unaccounted NextPC')
        counts.pop('start', None)
    visits = {f'{names[p]}@{p}': entries[p] for p in starts if names[p] in CURSORS | CONTEXTS}
    return dict(peak=dict(**peak, callers=readers, targets=targets), combined=combined, phases=groups, visits=visits)


def measure(tmp, run_file, compiler, source, expected, table):
    stats = json.loads(run_file.read_bytes())
    require(stats['elf_sha256'] == digest(compiler) and stats['input_sha256'] == digest(source)
            and stats['output_sha256'] == digest(expected), 'wrong build')
    with table.open() as f:
        names = {int(row['pc']): row['rules'] for row in csv.DictReader(f, delimiter='\t')}
    entries = [p for p, name in names.items() if name in CURSORS or name in CONTEXTS]
    require(entries and all(BASE <= p < BASE + compiler.stat().st_size and p%4 == 0 for p in entries),
            'invalid cursor locations')
    vm = instrument(tmp, directory(compiler.read_bytes()), entries, stats['stack_at_step'])
    dump = tmp/'events'
    _, actual = run(compiler, source, vm=vm, expect=expected.read_bytes(), env=dict(neutral_env(), DUMP=str(dump)))
    require(all(stats[key] == val for key, val in actual.items() if key != 'marker'), 'changed execution')
    return dict(compiler=digest(compiler), symbols=digest(table), source=digest(source),
                **summarize(dump, names, stats))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old', type=Path, help='previous release and symbols.tsv')
    parser.add_argument('costs', type=Path, help='scope_cost.py results')
    parser.add_argument('out', type=Path)
    parser.add_argument('--symbols', type=Path, default=ROOT/'logs/final/execution/production/symbols.tsv')
    args = parser.parse_args()
    old, src = args.old/'Verto.elf', args.old/'Verto.vt'
    with tempfile.TemporaryDirectory() as folder:
        results = {}
        for key, elf, data, expected, table in [('before', old, src, old, args.old/'symbols.tsv'),
                                                ('same-input', RELEASE, src, old, args.symbols),
                                                ('after', RELEASE, SOURCE, RELEASE, args.symbols)]:
            result = measure(Path(folder), args.costs/key/'run.json', elf, data, expected, table)
            results[key] = result
            print(key, {k: v['maximum'] for k, v in result['phases'].items()}, flush=True)
    # Carry attempts include unsuccessful alternatives. Compare each
    # producer separately so compensating changes cannot hide a lost step.
    def carries(run):
        return {name: counts['next_arms'] for name, counts in run['phases'].items()}

    require(carries(results['before']) == carries(results['same-input']), 'different carry attempts')
    for key in ('same-input', 'after'):
        run = results[key]
        require(all('NextPC -> NextPC' not in phase['opened'] for phase in run['phases'].values()),
                'recursive NextPC read', key)
        require(run['combined']['maximum'] < results['before']['combined']['maximum']
                and not run['peak']['cursors'], 'cursor chain at peak', key)
    record(args.out, results)

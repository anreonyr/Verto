"""Attribute reader frames at the peak of two r6 self-builds.

The PC pattern is specific to the shared r6 SuspendReader sequence. Only a
temporary copy of the host interpreter is instrumented. The guest is unchanged.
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
from common import FLAGS, ROOT, digest, record, require, run
from meter import BASE, directory, neutral_env, qword

WRITERS = [66756, 66760, 66764, 66768, 66772]  # SuspendReader, five consecutive stores


def instrument(folder):
    code = (ROOT / 'tools/Guest.c').read_text()
    for old, new in [
        ('int main(int argc', 'static uint32_t writer[(0x3000000-STACK)/8];\nint main(int argc'),
        ('    signal(SIGPIPE,SIG_IGN);',
         '    signal(SIGPIPE,SIG_IGN); uint64_t at=strtoull(getenv("AT"),NULL,10);'),
        ('      OBSERVE_WRITE();',
         '      OBSERVE_WRITE();\n      if(p>=STACK && p<0x3000000) writer[(p-STACK)/8]=BASE+4*i;'),
        ('OBSERVE_PC();',
         'OBSERVE_PC(); if(steps==at){ FILE *f=fopen(getenv("DUMP"),"w"); '
         'for(uint64_t a=STACK;a<r[stack];a+=8) '
         'fprintf(f,"%u,%lu\\n",writer[(a-STACK)/8],u64(memory(a,0))); fclose(f); }')
    ]:
        require(code.count(old) == 1, 'guest probe anchor changed', old)
        code = code.replace(old, new)
    src, vm = folder / 'peak.c', folder / 'peak'
    src.write_text(code)
    subprocess.run(['gcc', *FLAGS, src, '-o', vm], check=True)
    return vm


def peak(vm, run_dir, release, reference, symbols):
    log = json.loads((run_dir / 'run.json').read_bytes())
    elf, source = release / 'Verto.elf', release / 'Verto.vt'
    require(digest(elf) == reference['elf_sha256'] and digest(source) == reference['input_sha256']
            and all(log[k] == v for k, v in reference.items()), 'unexpected self-build')
    dump = vm.with_suffix('.csv')
    dump.unlink(missing_ok=True)
    env = dict(neutral_env(), AT=str(log['stack_at_step']), DUMP=str(dump))
    _, stats = run(elf, source, vm=vm, expect=elf.read_bytes(), env=env)
    rows = [tuple(map(int, s.split(','))) for s in dump.read_text().splitlines()]
    require(len(rows)*8 == stats['stack'] == log['stack'] and stats['steps'] == log['steps'],
            'changed execution')
    with symbols.open() as stream:
        names = {int(r['pc']): r['rules'] for r in csv.DictReader(stream, delimiter='\t')}
    starts = sorted(names)
    # One traversal step writes a pair and a zero phase word. The
    # transition to the tail changes only the second word, to Nil.
    image = elf.read_bytes()
    runtime = directory(image)['pc']
    require(WRITERS[0] == runtime['OpenDelay']+8, 'unexpected reader layout')
    walk = runtime['WalkTree']
    pair, head, tail = walk+76, walk+80, walk+136
    # TestLiteral saves the compiled return point before forcing a delay.
    # Its own return from InspectValue is the same for every such guard.
    literal = walk - 52
    offset = literal - BASE
    require(image[offset:offset+8] == bytes.fromhex('23b0170093878700'),
            'unexpected TestLiteral frame')
    phases = Counter()
    calls = []
    callers = Counter()
    literals = Counter()
    for i, (pc, value) in enumerate(rows):
        if pc == pair:
            phase = rows[i+1]
            require(phase in ((head, 0), (tail, qword(image, 208))), 'unexpected traversal phase', i)
            phases[phase[0]] += 1
        # InvokeWithArgument saves a one-word return point. Include its
        # rule, even when the point immediately above it is a runtime stub.
        if pc == runtime['ReturnValue']-20:
            slot = bisect_left(starts, value) - 1
            calls.append(dict(pc=value, rule=names[starts[slot]] if slot >= 0 else None))
        if pc == literal:
            slot = bisect_left(starts, value) - 1
            require(slot >= 0, 'unknown literal caller', value)
            literals[(value, names[starts[slot]])] += 1
        if pc != WRITERS[3]:
            continue
        require(i >= 3 and [w for w, _ in rows[i-3:i+2]] == WRITERS, 'incomplete reader', i)
        slot = bisect_left(starts, value) - 1
        # The runtime can also request a value before the first compiled rule.
        callers[(value, names[starts[slot]] if slot >= 0 else None)] += 1
    writes = Counter(pc for pc, _ in rows)
    require(writes[head] == phases[head] and writes[tail] == phases[tail], 'partial traversal frame')
    reader_bytes = sum(callers.values())*40
    walk_bytes = sum(phases.values())*16
    return dict(elf=digest(elf), symbols=digest(symbols), step=log['stack_at_step'],
                reader_bytes=reader_bytes, pair_bytes=walk_bytes,
                other_bytes=stats['stack']-reader_bytes-walk_bytes, calls=calls,
                heads=phases[head], tails=phases[tail], writes=dict(sorted(writes.items())),
                stack=stats['stack'], readers=sum(callers.values()),
                literal_callers=[dict(pc=addr, rule=name, count=n) for (addr, name), n in literals.most_common()],
                callers=[dict(pc=addr, rule=name, count=n) for (addr, name), n in callers.most_common()])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old', type=Path, help='previous release files and symbols.tsv')
    parser.add_argument('costs', type=Path, help='output directory of scope_cost.py')
    parser.add_argument('out', type=Path)
    parser.add_argument('--symbols', type=Path,
                        default=ROOT / 'logs/final/execution/production/symbols.tsv')
    args = parser.parse_args()
    costs = json.loads((args.costs / 'summary.json').read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        vm = instrument(Path(tmp))
        record(args.out, {key: peak(vm, args.costs / key, release, costs[key], table)
                          for key, release, table in [
                              ('before', args.old, args.old / 'symbols.tsv'),
                              ('after', ROOT / 'release', args.symbols)]})

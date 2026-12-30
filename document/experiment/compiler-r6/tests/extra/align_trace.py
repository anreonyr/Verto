"""Measure alignment decisions and the Invert calls nested inside parity tests.

Only a temporary copy of the host interpreter observes rule entries, literal
tests and their returns. The guest still compiles its input to the same bytes.
"""
import argparse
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


def watch(image, symbols):
    with symbols.open() as stream:
        names = {int(row['pc']): row['rules'] for row in csv.DictReader(stream, delimiter='\t')}

    def entry(rule):
        return [p for p, name in names.items() if name == rule]

    # Alternatives are separate entry points, attempted in source order.
    # Keep the two terminal arms, the label arm, and each ordinary word arm.
    arms = entry('AlignPackets')
    require(len(arms) in (4, 5), 'alignment rules changed')
    marks = dict(zip(arms, 'ABCDE'))
    marks.update({entry('Invert')[0]: 'invert', entry('AlignCode')[0]: 'code', entry('AlignStream')[0]: 'stream'})
    starts = sorted(names)
    require(arms == sorted(arms) and all(BASE <= p < BASE+len(image) and p%4 == 0 for p in starts),
            'bad symbol boundaries')
    for pc in arms[:2] + arms[3:]:
        end = starts[starts.index(pc)+1]
        # ld x5,0(x10) reads the tag immediately before jalr x1,x4,644
        # (TestAtom). The saved PC skips the eight-byte literal on return.
        hits = [p for p in range(pc, end, 4) if image[p-BASE:p-BASE+4] == bytes.fromhex('e7004228')]
        require(len(hits) == int(len(arms) == 5 or pc in arms[:2]), 'unexpected parity test', pc)
        for call in hits:
            require(image[call-BASE-4:call-BASE] == bytes.fromhex('83620500'), 'tag source changed')
            marks[call] = 'test'
            marks[call+12] = 'resume'
    return marks, len(arms)


def instrument(folder, marks):
    code = (ROOT/'tools/Guest.c').read_text()
    table = 'static unsigned char watch[MAX_IMAGE/4];\n'
    setup = '    FILE *events=fopen(getenv("DUMP"),"w"); if(!events) fail("open trace");\n'
    setup += ''.join(f'    watch[{(pc-BASE)//4}]=1;\n' for pc in marks)
    trace = ('if(unlikely(watch[i])) fprintf(events,"%u %lu %lu %lu\\n",'
             'BASE+4*i,steps,r[stack]-STACK,r[5]); ')
    for anchor, prefix in [('int main(int argc', table), ('    signal(SIGPIPE,SIG_IGN);', setup),
                           ('OBSERVE_PC();', trace), ('        return (int)status;', 'if(fclose(events)) fail("trace");\n')]:
        require(code.count(anchor) == 1, 'guest probe anchor changed', anchor)
        code = code.replace(anchor, prefix+anchor)
    src, vm = folder/'trace.c', folder/'trace'
    src.write_text(code)
    subprocess.run(['gcc', *FLAGS, src, '-o', vm], check=True)
    return vm


def alignment(lines, marks, arms, tags):
    counts, tests = Counter(), Counter()
    choices = []
    pending = None
    chain, terminal = [], {}
    for line in lines:
        pc, step, stack, tag = map(int, line.split())
        event = marks[pc]
        counts[event] += 1
        if event == 'stream':
            stream_entry = step
        elif event == 'invert':
            if pending is not None:
                # TestLiteral pushes the caller's PC, SuspendReader pushes
                # five more words. Each nested entry must add exactly 48 B.
                require(choices[-1] == 'A' and stack == pending + 48*(len(chain)+1), 'broken Invert chain', step)
                chain.append(dict(step=step, stack=stack))
        elif event == 'test':
            require(pending is None, 'nested alignment tests')
            tests[tag] += 1
            pending = stack
            if choices[-1] == 'A':
                terminal = dict(call=step, stack=stack)
        elif event == 'resume':
            require(stack == pending, 'unbalanced parity return', step)
            if choices[-1] == 'A':
                terminal['resume'] = step
            pending = None
        elif event in ('A', 'B', 'C', 'D', 'E'):
            if event == 'A':
                choices.append('')
            choices[-1] += event
    require(counts['stream'] == 1 and not counts['code'] and pending is None, 'expected one complete stream')
    # Successful alternatives are the last ones reached before the next
    # invocation. Labels precede both word alternatives and do not flip.
    rows = []
    words = 0
    for alt in choices[:-1]:
        if alt == 'ABC':
            rows.append('L')
        else:
            require(alt == ('ABCDE' if arms == 5 and words%2 else 'ABCD'), 'unexpected word', alt)
            rows.append('W')
            words += 1
    require(terminal and choices and choices[-1] == ('AB' if words%2 else 'A'), 'wrong last parity')
    # An odd incoming parity makes the word try the second alternative.
    require(counts['test'] == 1 + words%2 + (words + words//2 if arms == 5 else 0), 'lost parity test')
    require(tests[tags['Delay']] == int(arms == 4) and len(chain) == (words if arms == 4 else 0)
            and tests[tags['Atom']] + tests[tags['Delay']] == counts['test'], 'wrong parity tags')
    return dict(streams=counts['stream'], state_programs=counts['code'], entries=counts['A'], labels=rows.count('L'),
                words=words, padding=words%2, row_kinds=digest(''.join(rows).encode()),
                word_alternatives=[choices.count(a) for a in ('ABCD', 'ABCDE')][:arms-3],
                immediate_tests=tests[tags['Atom']], delayed_tests=tests[tags['Delay']],
                stream_entry=stream_entry, first_end_test=terminal,
                nested_inverts=len(chain), other_inverts=counts['invert']-len(chain),
                first_invert=chain[0] if chain else None, last_invert=chain[-1] if chain else None)


def measure(tmp, report, compiler, source, expected, symbols):
    image = compiler.read_bytes()
    stats = json.loads(report.read_bytes())
    require(stats['elf_sha256'] == digest(image) and stats['input_sha256'] == digest(source)
            and stats['output_sha256'] == digest(expected), 'wrong build')
    marks, arms = watch(image, symbols)
    dump = tmp/'events.txt'
    vm = instrument(tmp, marks)
    _, observed = run(compiler, source, vm=vm, expect=expected.read_bytes(),
                      env=dict(neutral_env(), DUMP=str(dump)))
    require(all(observed[k] == stats[k] for k in ('steps', 'status', 'size', 'heap', 'stack')), 'changed run')
    result = alignment(dump.read_text().splitlines(), marks, arms, directory(image)['tags'])
    return dict(compiler=digest(compiler), source=digest(source), symbols=digest(symbols), **result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old', type=Path, help='old Verto.elf, Verto.vt and symbols.tsv')
    parser.add_argument('costs', type=Path, help='output directory of scope_cost.py')
    parser.add_argument('out', type=Path)
    parser.add_argument('--symbols', type=Path, default=ROOT/'logs/final/execution/production/symbols.tsv')
    args = parser.parse_args()
    old, source = args.old/'Verto.elf', args.old/'Verto.vt'
    results = {}
    with tempfile.TemporaryDirectory() as folder:
        for key, elf, data, expected, symbols in [
            ('before', old, source, old, args.old/'symbols.tsv'),
            ('same-input', RELEASE, source, old, args.symbols),
            ('after', RELEASE, SOURCE, RELEASE, args.symbols)
        ]:
            run_file = args.costs/key/'run.json'
            results[key] = measure(Path(folder), run_file, elf, data, expected, symbols)
            print(key, results[key], flush=True)
    require(len({r['row_kinds'] for r in results.values()}) == 1, 'stream structure changed')
    record(args.out, results)

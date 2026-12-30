"""Attribute WalkTree calls and outstanding pair frames to the requesting rules.

Run after scope_cost.py. Both probes are in a temporary host interpreter.
The guest binaries, including the traversal and its proof stores, are unmodified.
"""
import argparse
from bisect import bisect_left
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from common import FLAGS, RELEASE, ROOT, SOURCE, digest, record, require, run
from meter import BASE, directory, neutral_env, qword


# InvokeWithArgument saves a return address immediately below the three
# words saved by WalkHead. LocalBase points just above those words.
ENTRY = r"""
static struct { uint64_t visits, pushes, depth, step; } counts[MAX_IMAGE/4];
"""
OBSERVE = r"""
if (unlikely(BASE+4*i == walk || BASE+4*i == walk+76)) {
    int push = BASE+4*i != walk;
    uint64_t base = push ? r[9] : r[stack]+24;
    if (base < STACK+32 || base > r[stack]+24 || base >= 0x3000000)
        fail("invalid WalkTree frame");
    uint64_t caller = u64(memory(base-32,0));
    if (caller < BASE || caller >= end || caller%4)
        fail("missing WalkTree caller");
    unsigned k = (caller-BASE)/4;
    if (!push) {
        ++counts[k].visits;
    } else {
        if (base > r[stack] || (r[stack]-base)%16 || !counts[k].visits)
            fail("invalid traversal depth");
        ++counts[k].pushes;
        uint64_t depth = (r[stack]-base)/16 + 1;
        if (depth > counts[k].depth) {
            counts[k].depth = depth;
            counts[k].step = steps;
        }
    }
}
"""
REPORT = r"""
FILE *f = fopen(getenv("DUMP"),"w");
if (!f) fail("open traversal counts");
for (unsigned k=0; k<count; ++k)
    if (counts[k].visits)
        fprintf(f,"%u %lu %lu %lu %lu\n",BASE+4*k,counts[k].visits,
                counts[k].pushes,counts[k].depth,counts[k].step);
if (fclose(f)) fail("write traversal counts");
"""


def instrument(tmp):
    code = (ROOT/'tools/Guest.c').read_text()
    for anchor, prefix in [
        ('int main(int argc', ENTRY+'\n#define WALK() do { '+OBSERVE.replace('\n',' ')+' } while(0)\n'),
        ('    signal(SIGPIPE,SIG_IGN);', '    uint64_t walk = strtoull(getenv("WALK"),NULL,10);\n'),
        ('OBSERVE_PC();', 'WALK(); '),
        ('        return (int)status;', REPORT)
    ]:
        require(code.count(anchor) == 1, 'guest probe anchor changed', anchor)
        code = code.replace(anchor, prefix+anchor)
    src, vm = tmp/'walk.c', tmp/'walk'
    src.write_text(code)
    subprocess.run(['gcc', *FLAGS, src, '-o', vm], check=True)
    return vm


def measure(vm, counters, elf, source, expected, symbols):
    report = json.loads(counters.read_bytes())
    image = elf.read_bytes()
    require(digest(image) == report['elf_sha256'] and digest(source) == report['input_sha256']
            and digest(expected) == report['output_sha256'], 'different self-build')
    walk = directory(image)['pc']['WalkTree']
    for offset, word in [(20,0x0097b023), (24,0x0017b423), (28,0x00a7b823),
                         (32,0x01878793), (36,0x00078493), (76,0x00a7b023),
                         (80,0x0007b423), (84,0x01078793)]:
        pos = walk-BASE+offset
        require(int.from_bytes(image[pos:pos+4], 'little') == word, 'unexpected WalkTree ABI', offset)
    dump = vm.with_suffix('.txt')
    env = dict(neutral_env(), WALK=str(walk), DUMP=str(dump))
    _, stats = run(elf, source, vm=vm, expect=expected.read_bytes(), env=env)
    require(all(stats[k] == report[k] for k in ('status','size','steps','stack','heap')), 'changed execution')
    with symbols.open() as stream:
        names = {int(row['pc']):row['rules'] for row in csv.DictReader(stream, delimiter='\t')}
    starts = sorted(names)
    sites = []
    for line in dump.read_text().splitlines():
        pc, visits, pushes, depth, step = map(int, line.split())
        # The word after the call must identify the projection stub.
        require(image[pc-BASE-4:pc-BASE] == bytes.fromhex('e700822a') and
                names.get(qword(image,pc-BASE)) == '@fe0a', 'unexpected call site', pc)
        name = names[starts[bisect_left(starts,pc)-1]]
        sites.append(dict(rule=name, return_pc=pc, visits=visits, pushes=pushes,
                          max_pairs=depth, pair_bytes=depth*16, first_max_step=step))
    require(sum(site['visits'] for site in sites) == report['events']['WalkTree']['visits'],
            'lost a traversal')
    return dict(compiler=digest(elf), source=digest(source), symbols=digest(symbols),
                steps=stats['steps'], stack=stats['stack'], sites=sites)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old', type=Path, help='prior Verto.elf, Verto.vt and symbols.tsv')
    parser.add_argument('costs', type=Path, help='output directory from scope_cost.py')
    parser.add_argument('out', type=Path)
    parser.add_argument('--symbols', type=Path, default=ROOT/'logs/final/execution/production/symbols.tsv')
    args = parser.parse_args()
    old, source = args.old/'Verto.elf', args.old/'Verto.vt'
    result = {}
    with tempfile.TemporaryDirectory() as tmp:
        vm = instrument(Path(tmp))
        for label, elf, data, expected, symbols in [
            ('before', old, source, old, args.old/'symbols.tsv'),
            ('same-input', RELEASE, source, old, args.symbols),
            ('after', RELEASE, SOURCE, RELEASE, args.symbols)
        ]:
            result[label] = measure(vm, args.costs/label/'run.json', elf, data, expected, symbols)
            print(label, result[label]['sites'], flush=True)
    record(args.out, result)

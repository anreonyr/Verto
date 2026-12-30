"""Show which alignment observations distinguish three incorrect substitutions."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from alignment import CASES, layouts, program
from common import FLAGS, GUEST, ROOT, RELEASE, compile_file, digest, record, require, run
from legacy import internal_path
from meter import qword

# Each row changes just one decision. Counts are wrong layouts, changes to
# accepted observations, then changes to the first fault of rejected ones.
EDITS = [
    ('count-label', '[item : AlignPackets [more, parity, zero]]',
     '[item : AlignPackets [more, Invert parity, zero]]', (62, 1, 0)),
    ('eager', 'item :: [?Label : _]', 'item :: #[?Label : _]', (0, 6, 4)),
    ('fixed-zero', '[words, ., Zero]', '[words, ., 0]', (31, 1, 0)),
]


def observe(text, folder, probe, compiler, vm):
    module, src, elf = (folder/name for name in ('Relocation.vt', 'Alignment.vt', 'Alignment.elf'))
    module.write_text(text)
    src.write_bytes(program(module))
    compile_file(compiler, src, elf, vm=vm)
    pool = qword(elf.read_bytes(), 216)
    outputs, cases, paths = {}, {}, {}
    for kind, shape, data, _ in layouts():
        got, _ = run(elf, data, vm=vm)
        outputs[kind+'/'+shape] = got.hex()
    for i, (name, _, _) in enumerate(CASES):
        data = bytes([i])
        got, stats = run(elf, data, vm=vm, status=None)
        if stats['status']:
            path = internal_path(probe, elf, data, stats)
            fault = stats['marker']
            require(fault in (65, 66) and path[-1] == pool + fault*256, name, path)
            paths[name] = path
            cases[name] = fault
        else:
            cases[name] = got.hex()
    return dict(module=digest(module), image=digest(elf), pool=pool, paths=paths), outputs, cases


def compare(out, compiler, vm):
    source = (ROOT/'src/Target/Image/Relocation.vt').read_text()
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        probe = folder/'marker-path'
        subprocess.run(['gcc', *FLAGS, '-DMARKER_PATH', ROOT/'tools/Guest.c', '-o', probe], check=True)
        base, outputs, cases = observe(source, folder, probe, compiler, vm)
        require(outputs == {k+'/'+s: expected.hex() for k, s, _, expected in layouts()},
                'original padding or layout changed')
        require(cases == {k: (v.hex() if isinstance(v, bytes) else v) for k, _, v in CASES},
                'original observation changed')
        base.update(layouts=len(outputs), observations=cases)
        report = dict(compiler=digest(compiler), original=base, edits={})
        for key, old, new, expected in EDITS:
            require(source.count(old) == 1, key, 'edit site changed')
            item, now, results = observe(source.replace(old, new), folder, probe, compiler, vm)
            changed = [k for k, value in outputs.items() if value != now[k]]
            accepted = {k: results[k] for k, v in cases.items() if isinstance(v, str) and v != results[k]}
            rejected = {k: results[k] for k, v in cases.items() if isinstance(v, int) and v != results[k]}
            counts = len(changed), len(accepted), len(rejected)
            require(counts == expected, key, counts, accepted, rejected)
            item.update(layout_changes=changed, output_changes=accepted, first_fault_changes=rejected)
            report['edits'][key] = item
            print('PASS', key, *counts)
    record(out, report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--vm', type=Path, default=GUEST)
    args = parser.parse_args()
    compare(args.out, args.compiler, args.vm)

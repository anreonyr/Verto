"""Compare two r6 compilers on each of their two sources."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from common import RELEASE, SOURCE, record, run
from meter import observe

COUNTERS = ('input_sha256', 'elf_sha256', 'output_sha256', 'input_bytes', 'image_bytes',
            'steps', 'allocated', 'peak', 'heap', 'collections', 'stack', 'size', 'stack_at_pc',
            'delays', 'published', 'claims', 'survivors', 'reachable_independent',
            'heap_loads', 'heap_stores')


def measure(old, out):
    out.mkdir(parents=True)
    prior = old / 'Verto.elf'
    source = old / 'Verto.vt'
    results = {}

    def sample(label, compiler, data, expected):
        _, stats = observe(compiler, data, out / label, expected=expected)
        results[label] = {key: stats[key] for key in COUNTERS}
        print(label, stats['steps'], stats['allocated'], stats['heap'], stats['stack'], flush=True)

    sample('before', prior, source, prior.read_bytes())
    sample('same-input', RELEASE, source, prior.read_bytes())
    sample('new-input', prior, SOURCE, RELEASE.read_bytes())
    sample('after', RELEASE, SOURCE, RELEASE.read_bytes())
    identity = b'\nMain x => x\n'
    target, _ = run(prior, identity)
    for n in (0, 256, 512, 1024, 2048, 4096):
        data = identity + b'Ignored x => x\n' * n
        sample(f'before-{n}', prior, data, target)
        sample(f'after-{n}', RELEASE, data, target)
    record(out / 'summary.json', results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old', type=Path, help='directory containing previous Verto.elf and Verto.vt')
    parser.add_argument('out', type=Path, help='new measurement directory')
    args = parser.parse_args()
    measure(args.old, args.out)

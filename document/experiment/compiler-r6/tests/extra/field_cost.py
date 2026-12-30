"""Separate tracing and sweep instructions in the two recorded self-builds."""
import argparse
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from common import ROOT, RELEASE, digest, record, require
from meter import BASE, directory
from trajectory import counts


def measure(compiler, folder):
    image = compiler.read_bytes()
    stat = json.loads((folder/'run.json').read_bytes())
    visits = counts(folder)
    require(stat['elf_sha256'] == stat['output_sha256'] == digest(image)
            and stat['pc_sha256'] == digest(gzip.decompress((folder/'pc.bin.gz').read_bytes()))
            and len(visits)*4 == len(image) and sum(visits) == stat['steps'], 'wrong self-build')
    pc = directory(image)['pc']
    scan, sweep, growth = [(pc[k]-BASE)//4 for k in ('Scan', 'Sweep', 'GrowRegion')]
    require(scan < sweep < growth and visits[scan] == visits[sweep] == stat['collections'],
            'unexpected collector boundaries')
    # Collector emits CollectRoots, EnqueueRoot and TraceEdges before Sweep,
    # followed by SweepArena and AfterSweep. Stop before the growth service.
    trace = sum(visits[scan:sweep])
    release = sum(visits[sweep:growth])
    return dict(compiler=digest(image), counts=stat['pc_sha256'], collections=visits[scan],
                trace=trace, sweep_and_decision=release, other=sum(visits)-trace-release,
                steps=sum(visits)), image[4*scan:4*growth]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old', type=Path, help='previous Verto.elf and g3/{run.json,pc.bin.gz}')
    parser.add_argument('out', type=Path)
    parser.add_argument('--current', type=Path, default=ROOT/'logs/final/measure/g3')
    args = parser.parse_args()
    before, prior = measure(args.old/'Verto.elf', args.old/'g3')
    after, current = measure(RELEASE, args.current)
    require(prior == current, 'collector code changed')
    record(args.out, dict(before=before, after=after, code=digest(current)))
    print('PASS identical collector, PC counts and both totals checked')

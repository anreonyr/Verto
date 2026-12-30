"""Paired self-compile timings. Check every byte and keep CPU time separate from wall time."""
import argparse
import platform
from resource import getrusage, RUSAGE_CHILDREN
from statistics import median
from time import perf_counter
from pathlib import Path

from common import ROOT, R5, SEED, GUEST, SOURCE, RELEASE, digest, run, record, require


def cpu():
    times = getrusage(RUSAGE_CHILDREN)
    return times.ru_utime + times.ru_stime


def sample(vm, compiler, source):
    binary, payload = compiler.read_bytes(), source.read_bytes()
    start = perf_counter()
    begin = cpu()
    output, stats = run(compiler, payload, vm=vm, expect=binary)
    return dict(cpu_seconds=round(cpu() - begin, 6), wall_seconds=round(perf_counter() - start, 6),
                compiler=digest(binary), input=digest(payload), output=digest(output), stats=stats)


def measure(vm, out):
    require(not out.exists(), 'choose a new output file')
    stages = {'r5': (SEED, R5 / 'release/Verto.vt'), 'r6': (RELEASE, SOURCE)}
    rows = {name: [] for name in stages}
    # Reverse the order after each pair, so each process has the same runner.
    order = ['r5', 'r6', 'r6', 'r5', 'r5', 'r6']
    for name in order:
        result = sample(vm, *stages[name])
        rows[name].append(result)
        print(name, result['cpu_seconds'], result['wall_seconds'], result['output'], flush=True)
    medians = {name: {metric: median(run[metric] for run in runs)
                      for metric in ('cpu_seconds', 'wall_seconds')} for name, runs in rows.items()}
    record(out, dict(command='make guest && python3 tools/timing.py build/timing.json',
                     runner=digest(vm), guest_source=digest(ROOT / 'tools/Guest.c'), order=order,
                     platform=platform.platform(), observations=rows, median=medians))
    print(medians)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--vm', type=Path, default=GUEST)
    args = parser.parse_args()
    measure(args.vm, args.out)

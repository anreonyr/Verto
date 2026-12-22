"""Measure complete supply rounds and verify the final response by direct replay."""
from argparse import ArgumentParser
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from time import monotonic


def counters(line):
    fields = dict(item.split('=', 1) for item in line.split())
    seconds = float(fields.pop('time').rstrip('s'))
    return {k:int(v) for k,v in fields.items()}, seconds


def profile(compiler, source, goal, transcript):
    start = monotonic()
    full = run(['build/supply', compiler, source, goal, transcript],
               capture_output=True, check=True)
    elapsed = monotonic() - start
    rounds = []
    phase = 'request'
    for line in full.stderr.decode().splitlines():
        if line.startswith('run '):
            phase = line
        elif line.startswith('exit='):
            rounds.append((phase, *counters(line)))
            phase = 'request'
    _, final, cpu = rounds.pop()
    rounds.append(('compile',final,cpu))
    replay = run(['build/run', compiler], input=transcript.read_bytes(),
                 capture_output=True, check=True)
    observed, cpu = counters(replay.stderr.decode().splitlines()[-1])
    if replay.stdout != b'\0' + full.stdout or observed != final:
        raise RuntimeError(f'{goal} replay mismatch')
    print(f'{goal} full {elapsed:.3f}s, {sum(c["steps"] for _,c,_ in rounds)} steps')
    for phase,c,cpu in rounds + [('replay',observed,cpu)]:
        print(f'{phase:30} {c["input"]:7} {c["steps"]:12} {c["heap"]:12} '
              f'{cpu:7.2f} {cpu*1e9/c["steps"]:6.2f}', flush=True)


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--compiler',default='tool/seed.elf')
    parser.add_argument('--source',default='source')
    parser.add_argument('goals',nargs='*',default=['core','map','mixed'])
    args = parser.parse_args()
    print('phase, input bytes, instructions, heap bytes, CPU s, ms per million')
    with TemporaryDirectory() as folder:
        for goal in args.goals:
            profile(args.compiler,args.source,goal,Path(folder)/'input')

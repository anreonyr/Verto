#!/usr/bin/env python3
"""Verify a Verto distribution in the baseline RV64I interpreter.

python3 accept/bootstrap.py release --seed baseline/Verto.elf --out evidence/bootstrap
Each run has its own subdirectory of --out. The optional seed pass is
independent. Neither pass replaces language or machine-binding tests.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

BASE = Path(__file__).resolve().parents[1] / 'baseline'
CORE = 'b9f940eb35a24c8d3fcfd479edda42654886f4e311c75db421f48c7b67a62666'


def digest(data):
    return sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_image(data, name):
    require(len(data) >= 200 and len(data) % 4 == 0 and
            data[:7] == b'\x7fELF\x02\x01\x01' and
            data[16:20] == b'\x02\x00\xf3\x00', f'{name}: not an RV64 ELF executable')


def verify(args, work, report):
    source = (args.release / 'Verto.vt').read_bytes()
    dist = (args.release / 'Verto.elf').read_bytes()
    checks = args.baseline / 'check'
    core = json.loads((checks / 'Inputs.json').read_bytes())['Rewrite.vt'].encode()
    report.update(core=digest(core), source=digest(source), distribution=digest(dist),
                  interpreterSource=digest((checks / 'Guest.c').read_bytes()))
    require(digest(core) == CORE and source.count(core) == 1,
            'source must contain exactly one byte-identical reference Core')
    check_image(dist, 'distribution')
    guest = work / 'guest'
    with (work / 'gcc.log').open('wb') as log:
        subprocess.run(['gcc', '-O3', '-fno-crossjumping', '-fno-gcse', '-fno-tree-tail-merge',
                        '-std=gnu11', str(checks / 'Guest.c'), '-o', str(guest)],
                       stderr=log, check=True, timeout=120)

    def run(image, data, label):
        with (work / (label + '.log')).open('wb') as log:
            process = subprocess.run([str(guest), str(image)], input=data,
                                     stdout=subprocess.PIPE, stderr=log, timeout=args.timeout)
        require(process.returncode == 0, f'{label}: exit {process.returncode}, see {label}.log')
        stats = json.loads((work / (label + '.log')).read_bytes())
        require(stats['status'] == 0 and stats['size'] == len(process.stdout)
                and stats['steps'] > 0, f'{label}: invalid guest status or length')
        report['runs'][label] = dict(stats, compilerOrProgram=digest(image.read_bytes()),
                                     input=digest(data), output=digest(process.stdout))
        return process.stdout

    def chain(name, first):
        check_image(first, name)
        image = work / (name + '-0.elf')
        image.write_bytes(first)
        stages = []
        for stage in range(1, 4):
            label = f'{name}-{stage}'
            data = run(image, source, label)
            check_image(data, label)
            image = work / (label + '.elf')
            image.write_bytes(data)
            stages.append(data)
            print(label, digest(data), report['runs'][label]['steps'], flush=True)
        report[name] = dict(secondMatchesThird=stages[1] == stages[2],
                            thirdMatchesDistribution=stages[2] == dist,
                            firstMatchesDistribution=stages[0] == dist)
        require(stages[1] == stages[2] == dist, f'{name}: generations 2, 3 and release differ')
        if name == 'release':
            require(stages[0] == dist, 'distribution did not immediately reproduce itself')
        return image

    stable = chain('release', dist)
    # Guard against a binary that merely emits itself for any input.
    sample = run(stable, b'\nMain input => input\n', 'compile-echo')
    check_image(sample, 'echo')
    require(sample != dist, 'echo compiled to the compiler itself')
    echo = work / 'echo.elf'
    echo.write_bytes(sample)
    data = bytes(range(256))
    require(run(echo, data, 'run-echo') == data, 'echo output differs')
    if args.seed is not None:
        first = args.seed.read_bytes()
        report['seedImage'] = digest(first)
        report['seedSameAsDistribution'] = (first == dist)
        chain('seed', first)
    else:
        report['seed'] = 'not tested'
    report['passed'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release', type=Path, help='directory with Verto.vt and Verto.elf')
    parser.add_argument('--baseline', type=Path, default=BASE)
    parser.add_argument('--seed', type=Path, help='also run an independent three-stage seed build')
    parser.add_argument('--out', type=Path, help='parent of new log directory (default: system temp)')
    parser.add_argument('--timeout', type=float, default=240, help='seconds per guest run')
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(exist_ok=True, parents=True)
    work = Path(tempfile.mkdtemp(prefix='verto-bootstrap-', dir=args.out)).resolve()
    print('Evidence:', work, flush=True)
    report = {'passed': False, 'runs': {}}
    try:
        verify(args, work, report)
    except Exception as exc:
        report['error'] = str(exc)
        print('FAIL:', exc, file=sys.stderr)
    finally:
        (work / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    if not report['passed']:
        return 1
    print('PASS: release fixed point and echo; seed chain',
          'verified' if args.seed else 'not tested')
    return 0


if __name__ == '__main__':
    sys.exit(main())

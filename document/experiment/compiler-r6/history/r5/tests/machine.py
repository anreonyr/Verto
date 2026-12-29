#!/usr/bin/env python3
"""Compare whole, compiled ELF executions with the supplied independent oracle."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import secrets
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'accept'), str(ROOT/'tools')]
from machine_cases import generate
from rvstate import execute, parse_state, WINDOW, RW, BASE, read_elf


def check(condition, *info):
    if not condition:
        raise ValueError(info)


def compile_source(guest, compiler, src, expected_error=None):
    def run(data):
        p = subprocess.run([guest, compiler], input=data, capture_output=True, timeout=180)
        check(p.returncode in (0, 1), p.returncode, p.stderr[:140])
        stats = json.loads(p.stderr)
        check(stats['status'] == p.returncode and stats['size'] == len(p.stdout), stats)
        return p.stdout, stats
    code, stats = run(src)
    if expected_error or stats['status']:
        msg, diag_status = run(b'\2'+src)
        check(expected_error and stats['status'] == 1 and not code and diag_status['status'] == 0 and
              msg.startswith(expected_error.encode()+b' '), stats, expected_error, msg[:160])
        stats['error'] = msg.decode()
    else:
        read_elf(code)
    stats['source_sha256'] = hashlib.sha256(src).hexdigest()
    if code:
        stats['elf_sha256'] = hashlib.sha256(code).hexdigest()
    return code, stats


def source_for(name):
    if name == 'swap_form':
        return ROOT/'targets/Swap.vt'
    return ROOT/'examples/machine'/(name+'.vt')


def compare(name, image, trial, rng, record):
    initial = trial['initial']
    want = trial['cases'][name]['expect']
    # Test unrelated registers and bytes, including the guards on the test window.
    regs, mem, start, size = parse_state(initial)
    for i in range(1, 32):
        if i not in (5, 6, 7, 8):
            regs[i] = rng.getrandbits(64)
    pos = start - RW
    mem[:pos] = rng.randbytes(pos)
    mem[pos+size:] = rng.randbytes(WINDOW-pos-size)
    out = execute(image, regs, mem, trace=record)
    expected_mem = bytearray(mem)
    expected_mem[pos:pos+size] = bytes.fromhex(want['memory'])
    check(out.status == 0 and out.memory == expected_mem, name, out.status, out.memory[pos:pos+size].hex(), want)
    for key, value in want['registers'].items():
        check(out.regs[int(key[1:])] == int(value, 0), name, key, out.regs[5:8], want)
    for i in (0, 1, 2, 3, 4, 7, 8, 9):
        check(out.regs[i] == regs[i], name, 'unexpected register change', i)
    check(out.regs[28:30] == [int(s, 0) for s in want['probes']], name, 'observed content', out.regs[28:30])
    check(out.regs[30:32] == [int(want['bindings'][s][1:]) for s in ('a', 'b')], name, 'bindings', out.regs[30:32])
    if record:
        accesses = [(e['access'], e['address'] - BASE, e['width']) for e in out.trace if 'access' in e]
        if name == 'snapshot':
            check(accesses == [('read',0,8), ('write',0,8), ('read',0,8), ('write',8,8)], name, accesses)
        elif name == 'broadcast':
            check(accesses == [('read',0,8), ('write',16,8)], name, accesses)
        elif name == 'alias':
            check(not accesses, name, accesses)
        return dict(initial=initial, expected=want, observed=out.packet(start, size))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('guest', type=Path)
    parser.add_argument('compiler', type=Path)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--save', type=Path)
    parser.add_argument('--seed', type=int)
    parser.add_argument('--rounds', type=int, default=32)
    args = parser.parse_args()
    fresh = args.seed if args.seed is not None else secrets.randbits(53)
    check(fresh != 42 and args.rounds >= 2, 'use a fresh seed and at least two rounds')
    sets = [generate(42, 4), generate(fresh, args.rounds)]
    check(sets[0] == json.loads((ROOT/'accept/example.json').read_text()), 'fixed sample diverged')
    rng = random.Random(fresh+1)
    trial = sets[0]['rounds'][0]
    report = dict(compiler_sha256=hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
                  seeds=[(t['seed'], len(t['rounds'])) for t in sets], cases={})
    print('seeds, rounds', report['seeds'])
    failures = 0
    total = 0
    for name, test in trial['cases'].items():
        file = source_for(name)
        try:
            image, stats = compile_source(args.guest.resolve(), args.compiler.resolve(), file.read_bytes(),
                                          'E04' if 'reject' in test else None)
            detail = dict(source=str(file.relative_to(ROOT)), compile=stats)
            report['cases'][name] = detail
            if 'reject' in test:
                print('PASS', name, stats['error'], 'no image')
                continue
            if args.save:
                args.save.mkdir(exist_ok=True, parents=True)
                (args.save/(name+'.elf')).write_bytes(image)
            runs = 0
            for suite in sets:
                for tr in suite['rounds']:
                    obs = compare(name, image, tr, rng, not runs)
                    if not runs:
                        detail['first'] = obs
                    runs += 1
                    total += 1
            detail['runs'] = runs
            print('PASS', name, runs, 'executions', len(image), 'bytes')
        except Exception as ex:
            print('FAIL', name, ex)
            failures += 1
    print('FAIL' if failures else 'PASS', len(trial['cases'])-failures, 'of 19 cases,', total, 'state ELF executions')
    report.update(failures=failures, executions=total)
    if args.report:
        args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n')
    return int(bool(failures))


if __name__ == '__main__':
    sys.exit(main())

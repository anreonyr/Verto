"""Audit old supply.c traces. Run replay.py BUILD requests/evidence/targets.tsv > replay.tsv.
BUILD contains matching GOAL.log, GOAL.src and GOAL.elf for each goal.
Times are sums of runner clock() samples, rounded per invocation, not elapsed time.
"""
import csv
import hashlib
from pathlib import Path
import re
import sys


def audit(folder, ref):
    goal = ref['goal']
    packet = (folder / (goal + '.src')).read_bytes()
    elf = (folder / (goal + '.elf')).read_bytes()
    log = (folder / (goal + '.log')).read_text().splitlines()
    assert hashlib.sha256(elf).hexdigest() == ref['structuralSHA256']
    assert hashlib.sha256(packet).hexdigest() == ref['packetSHA256']
    assert len(elf) == int(ref['structuralBytes']) and packet[:1] == b'\1'
    cursor = 1

    def record():
        nonlocal cursor
        first = packet.index(b':', cursor) + 1
        length = packet[cursor:first-1]
        assert length.isdigit()
        last = first + int(length)
        assert packet[last:last+1] == b','
        cursor = last + 1
        return packet[first:last]

    assert record() == goal.encode()
    physical = len(record())  # Build.vt is in the initial message.
    seen = set()
    compilers, generators = [], []
    pending = None
    previous = 0
    for line in log:
        if line.startswith('... '):
            continue
        if line.startswith(('read ', 'run ')):
            mode, key = line.split(' ', 1)
            assert pending is None and compilers and key not in seen
            assert (mode == 'run') == key.startswith('@/') and record() == key.encode()
            seen.add(key)
            answer = record()
            if mode == 'run':
                pending = len(answer)
            else:
                physical += len(answer)
            continue
        assert line.startswith('exit=0 '), line
        row = {k: int(v) for k, v in re.findall(r'(\w+)=(\d+)\b', line)}
        row['cs'] = int(re.search(r'time=(\d+\.\d\d)s$', line)[1].replace('.', ''))
        assert row['steps'] == sum(row[k] for k in ('add','ld','sd','jalr','ecall'))
        if pending is not None:
            assert row['output'] == pending
            generators.append(row)
            pending = None
        else:
            # Each new invocation consumes the entire prefix seen to this point.
            assert row['input'] == cursor > previous
            previous = cursor
            compilers.append(row)
    assert previous == cursor == len(packet) and pending is None
    assert compilers[-1]['output'] == 1 + len(elf)
    assert len(seen) == int(ref['wireKeys']) and len(generators) == int(ref['generatorSlots'])
    runs = compilers + generators
    steps = sum(r['steps'] for r in runs)
    assert steps == int(ref['structuralSteps'])
    total = sum(r['input'] for r in compilers)
    return dict(goal=goal, compilerRuns=len(compilers), restarts=len(compilers)-1,
                physicalBytes=physical, generatorAnswerBytes=sum(r['output'] for r in generators),
                packetBytes=len(packet), compilerInputBytes=total, replayBytes=total-len(packet),
                generatorRuns=len(generators), generatorInputBytes=sum(r['input'] for r in generators),
                generatorSteps=sum(r['steps'] for r in generators),
                preFinalCompilerSteps=sum(r['steps'] for r in compilers[:-1]),
                finalCompilerSteps=compilers[-1]['steps'], steps=steps,
                peakGuestHeap=max(r['heap'] for r in runs), peakGuestStack=max(r['stack'] for r in runs),
                cpuCentiseconds=sum(r['cs'] for r in runs))


if __name__ == '__main__':
    if len(sys.argv) != 3 or not __debug__:
        raise SystemExit(__doc__ + 'Enable Python assertions.')
    with open(sys.argv[2], newline='') as src:
        rows = [audit(Path(sys.argv[1]), r) for r in csv.DictReader(src, delimiter='\t')]
    out = csv.DictWriter(sys.stdout, fieldnames=rows[0], delimiter='\t', lineterminator='\n')
    out.writeheader()
    out.writerows(rows)

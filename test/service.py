"""Check the same stream protocol over Linux syscalls and in-memory windows."""
import csv
import json
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import tempfile

from runtime import variant


CASES = [
    # name, input, read completions, write completions, exit status, committed bytes
    ('empty', b'', [], [], 0, b''),
    ('binary', bytes(range(256)), [], [], 0, bytes(range(256))),
    ('retry', b'A\0B\xffCD', [-4, -4, 1, -4], [-4, 1, -4], 0, b'A\0B\xffCD'),
    ('eof', b'WXYZ', [1, 1, -2], [], 0, b'WX'),
    ('read-error', b'INPUT', [1, 1, -1], [], 1, b''),
    ('write-error', b'OUTPUT', [], [1, -4, 1, -1], 1, b'OU'),
    ('zero-write', b'OUTPUT', [], [1, -2], 1, b'O'),
    ('late-failure', b'Foo', [], [], 1, b''),
    ('other-branch', b'Bar', [], [], 0, b'P'),
    ('short', bytes(range(23)), [-4, 2, 7, 3, 19, 6], [3, -4, 2, 9, 4, 5, 1, 3], 0, bytes(range(23))),
    ('partial-error', b'abcdefghijkl', [6, 8], [4, 2, -1], 1, b'abcdef'),
    ('early-eof', b'0123456789', [4, 2, -2], [2, 5], 0, b'012345'),
]


def exercise(root, buffered, compiler):
    run = root / 'run'
    subprocess.run([*shlex.split(os.getenv('CC', 'cc')), '-std=gnu11', '-O2', '-DOBSERVER',
                    '-DBUFFERED' if buffered else '-DINJECT_IO', 'tool/Guest.c', '-o', run], check=True)
    programs = [b'\nMain bytes => bytes\n', Path('test/runtime/LateFailure.vt').read_bytes()]
    images = []
    for i, source in enumerate(programs):
        image = root / f'program{i}.elf'
        with image.open('wb') as output:
            subprocess.run(['build/run', compiler], input=source, stdout=output, check=True, timeout=120)
        images.append(image)
    env = {k: v for k, v in os.environ.items() if not k.startswith('VERTO_')}
    env.update(VERTO_CURSORS=str(root / 'cursors'), VERTO_SERVICES=str(root / 'events'),
               VERTO_REPORT=str(root / 'report'))
    count = 0
    for case in CASES:
        name, data, reads, writes, status, expected = case
        if not buffered and any(n > 1 for n in reads + writes):
            continue
        env.update(VERTO_READS=','.join(map(str, reads)), VERTO_WRITES=','.join(map(str, writes)))
        special = name in ('late-failure', 'other-branch')
        child = subprocess.run([run, images[special]], input=data, capture_output=True, env=env, timeout=10)
        if (child.returncode, child.stdout) != (status, expected):
            raise ValueError(name, buffered, child.returncode, child.stdout, child.stderr[:250])
        verify(root, buffered, case, special)
        count += 1
    print('PASS', count, 'buffered' if buffered else 'syscall', 'stream cases')


def completions(kind, grants, remaining):
    script = iter(grants)
    offset = 0
    while kind == 'Read' or remaining:
        offered = 8 if kind == 'Read' else min(8 - offset, remaining)
        cap = next(script, 1)
        actual = 0 if cap == -2 else min(cap, offered, remaining)
        yield kind, 0x02000000 + offset * 8, offered, actual
        if actual == -4:
            continue
        if actual <= 0:
            return
        remaining -= actual
        if kind == 'Write':
            offset = (offset + actual) % 8


def verify(root, buffered, case, special):
    name, data, reads, writes, status, committed = case
    report = json.loads((root / 'report').read_bytes())
    if (report['status'], report['size'], report['exit_calls']) != (status, len(committed), 1):
        raise ValueError(name, report)
    with (root / 'events').open() as f:
        trace = list(csv.DictReader(f))
    requests = list(completions('Read', reads, len(data)))
    consumed = sum(max(0, item[-1]) for item in requests)
    # Echo offers only the received prefix. A failed read or validation prevents output.
    produced = len(committed) if special else consumed if requests[-1][-1] == 0 else 0
    delivered = list(completions('Write', writes, produced))
    expected = requests + delivered
    if len(trace) != 2 * len(expected):
        raise ValueError(name, 'request count', len(expected), len(trace))
    for (kind, cursor, offered, result), q, r in zip(expected, trace[::2], trace[1::2]):
        if (q['event'] != kind + 'Bytes' or r['event'] != kind + 'Reply'
                or int(q['cursor']) != cursor or int(r['cursor']) != cursor
                or int(q['offered']) != offered or int(r['offered']) != offered
                or int(r['result']) != result or int(q['step']) >= int(r['step'])):
            raise ValueError(name, q, r, (kind, cursor, offered, result))
    if (report['input_nodes'] != consumed or report['events']['Done']['visits'] != 1 - status
            or report['events']['ServiceFailure']['visits'] != status):
        raise ValueError(name, report)
    if buffered:
        cursors = json.loads((root / 'cursors').read_bytes())
        if cursors != dict(read=consumed, written=report['size'],
                           read_script=len(reads), write_script=len(writes)):
            raise ValueError(name, cursors)
    calls = (0, 0) if buffered else (len(requests), len(delivered))
    if (report['read_calls'], report['write_calls']) != calls:
        raise ValueError(name, 'unexpected syscall count')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        exercise(root, False, 'build/Verto.elf')
        variant.prepare(root)
        shutil.copytree("test/runtime/Memory", root / "Compiler/Target/Memory")
        with (root / "Build.vt").open("a") as script:
            script.write('\nBuffered ~ => Target ["ISA/RV64I", "ABI", "Memory", "Image"]\n')
        buffered = variant.build(root, "Buffered")
        exercise(root, True, buffered)

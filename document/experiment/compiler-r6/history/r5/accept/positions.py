"""Test a position as a tree, then pass target-selected transfers unchanged to Move.vt.

python3 accept/positions.py ./guest tree/Verto.elf rules/Positions.vt
python3 accept/positions.py ./guest release/Verto.elf targets/Positions.vt
"""
from pathlib import Path
import json
import random
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
vm, compiler, source = (Path(s).resolve() for s in sys.argv[1:])


def run(program, data, rc=0):
    p = subprocess.run([vm, program], input=data, capture_output=True, timeout=90)
    stats = json.loads(p.stderr)
    if p.returncode != rc or stats['status'] != rc or stats['size'] != len(p.stdout):
        raise ValueError((program.name, data[:32], p.returncode, p.stderr[:150]))
    if rc and p.stdout:
        raise ValueError('Failure produced an output')
    return p.stdout


def compile_program(src, dest):
    image = run(compiler, src.read_bytes())
    if not image.startswith(b'\x7fELF\x02\x01') or image[18:20] != b'\xf3\x00':
        raise ValueError('Expected RV64 ELF')
    dest.write_bytes(image)
    return dest


def check(actual, expected, label):
    if actual != expected:
        raise ValueError((label, actual[:256].hex(), expected[:256].hex()))


with tempfile.TemporaryDirectory() as temp:
    d = Path(temp)
    probes = compile_program(source, d/'positions.elf')
    rng = random.Random(9127)
    triples = [b'abc', b'xxx', bytes([0, 255, 0]), bytes([255, 0, 255])]
    triples += [bytes(rng.randrange(256) for _ in range(3)) for _ in range(60)]
    for triple in triples:
        a, b, c = triple
        expected = triple * 2 + bytes([b, a, b]) + b'NYY' + bytes([c])
        check(run(probes, b'T' + triple), expected, triple)
    run(probes, b'F', rc=1)
    for marker in b'NKPLRZU':
        name = bytes([marker])
        check(run(probes, b'U' + name), name, name)
    for policy in (b'A', b'B'):
        for marker in (b'U', b'N', b'Z'):
            run(probes, policy + marker, rc=1)
    print('PASS 64 shape/equality probes, 7 logical projections, 1 demanded fault, 6 target refusals')

    move = compile_program(ROOT/'rules/Move.vt', d/'move.elf')
    raw, binary = d/'raw', d/'move.bin'
    subprocess.run(['gcc', '-O2', '-std=gnu11', ROOT/'accept/Raw.c', '-o', raw], check=True)
    # Only the reference state knows the expected registers. The physical
    # execution below takes the exact record and bytes emitted by Verto.
    expected_dest = {b'AL': 5, b'AR': 5, b'BL': 5, b'BR': 7,
                     b'AK': 9, b'BK': 9, b'AP': 11, b'BP': 11}
    codes = {}
    for name, dest in expected_dest.items():
        record = run(probes, name)
        code = run(move, record)
        if len(record) != 7 or len(code) != 4:
            raise ValueError((name, record, code))
        codes[name] = code
        binary.write_bytes(code)
        for i in range(8):
            regs = [0] + [rng.getrandbits(64) for _ in range(31)]
            mem = bytes(rng.getrandbits(8) for _ in range(4096))
            initial = struct.pack('<32Q', *regs) + mem
            regs[dest] = regs[6]
            expected = struct.pack('<32Q', *regs) + mem
            result = subprocess.run([raw, binary], input=initial, capture_output=True,
                                    timeout=10, check=True)
            check(result.stdout, expected, (name, i))
    if codes[b'AL'] != codes[b'AR'] or codes[b'BL'] == codes[b'BR']:
        raise ValueError('Incorrect target aliasing')
    print('PASS 64 RV64I register transfers. A maps both forks to x5. B maps them to x5 and x7.')

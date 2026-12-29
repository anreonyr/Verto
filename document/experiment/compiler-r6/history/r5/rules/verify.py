"""Compile Move.vt, then decode its output independently. No instructions are assembled here.

Run with: python3 verify.py /path/to/guest /path/to/Verto.elf
Output validation only. Register x0 and unaligned displacements are legal
encodings, but this harness does not assume any execution semantics for them.
"""
from pathlib import Path
import json
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
R, M = ord('R'), ord('M')


def decode(w):
    """Recover the wire record from one RV64I little-endian instruction."""
    opcode, funct3 = w & 127, w >> 12 & 7
    rd, rs1, rs2 = w >> 7 & 31, w >> 15 & 31, w >> 20 & 31
    if (opcode, funct3) == (0x03, 3):
        dst, src, disp = (R, rd), (M, rs1), w >> 20
    elif (opcode, funct3) == (0x23, 3):
        dst, src, disp = (M, rs1), (R, rs2), (w >> 25) << 5 | rd
    elif (opcode, funct3) == (0x13, 0) and w >> 20 == 0:
        dst, src, disp = (R, rd), (R, rs1), 0
    else:
        raise ValueError(f'unexpected instruction {w:08x}')
    return bytes((*dst, *src, disp >> 8, disp >> 4 & 15, disp & 15))


def main():
    vm, compiler = (Path(p).resolve() for p in sys.argv[1:])

    def run(image, data, status=0):
        p = subprocess.run([vm, image], input=data, capture_output=True, timeout=90)
        if p.returncode != status or json.loads(p.stderr)['status'] != status:
            raise ValueError((image, p.returncode, p.stderr[:200]))
        if status and p.stdout:
            raise ValueError('rejected stream emitted a partial program')
        return p.stdout

    with tempfile.TemporaryDirectory() as d:
        elf = Path(d) / 'Move.elf'
        code = run(compiler, (HERE / 'Move.vt').read_bytes())
        if not code.startswith(b'\x7fELF\x02\x01') or code[18:20] != b'\xf3\0':
            raise ValueError('compiler did not produce a 64-bit RISC-V ELF')
        elf.write_bytes(code)
        sample = bytes.fromhex('52054d0a000000 4d0a5205000008 52065205000000')
        result = run(elf, sample)
        if result != bytes.fromhex('83320500 23345500 13830200'):
            raise ValueError(result.hex())
        print('LD x5,0(x10) / SD x5,8(x10) / ADDI x6,x5,0:', result.hex())

        records = []
        for u in range(4096):
            d, s = u & 31, u >> 5 & 31
            for dt, st in ((R, M), (M, R)):
                records.append(bytes((dt, d, st, s, u >> 8, u >> 4 & 15, u & 15)))
            if u < 1024:
                records.append(bytes((R, d, R, s, 0, 0, 0)))
        for start in range(0, len(records), 128):
            batch = records[start:start + 128]
            out = run(elf, b''.join(batch))
            if len(out) != 4 * len(batch):
                raise ValueError((start, len(out)))
            for expected, (word,) in zip(batch, struct.iter_unpack('<I', out)):
                actual = decode(word)
                if expected != actual:
                    raise ValueError((expected.hex(), actual.hex(), hex(word)))
        print('PASS', len(records), 'encodings. All 4096 displacement fields per memory form and all 1024 register pairs per form.')

        invalid = (
            '4d0a4d05000000',  # memory to memory unsupported
            '524d4d05000000',  # invalid destination register
            '52054d20000000',  # invalid base register
            '52054d05000010',  # invalid displacement nibble
            '52055205000001',  # nonzero register-to-register displacement
            '52054d050000',    # short record
            '53054d05000000',  # unknown space
        )
        for item in invalid:
            run(elf, bytes.fromhex(item), 1)
            run(elf, sample + bytes.fromhex(item), 1)
        print('PASS', len(invalid) * 2, 'rejected inputs. No output on errors.')


if __name__ == '__main__':
    main()

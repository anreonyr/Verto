"""Instruction encodings and guest faults must stop at the offending PC."""
from pathlib import Path
from struct import pack_into
from subprocess import run
from tempfile import TemporaryDirectory
from support import RUN, ROOT

with TemporaryDirectory() as folder:
    image = Path(folder)/'case.elf'
    text = bytearray((ROOT/'tool/seed.elf').read_bytes())
    for instruction,reason in [
        (0,'unexpected opcode'),(51|1<<25,'not add'),(3,'not ld'),
        (35,'not sd'),(103|1<<12,'not jalr'),(115|1<<7,'not ecall'),
        (3|3<<12,'bad load'),(35|3<<12,'bad store'),(103,'bad PC'),
        (115,'IO address')]:
        pack_into('<I',text,416,instruction)
        image.write_bytes(text)
        result = run([RUN,image],input=b'',capture_output=True)
        pc = '0' if reason=='bad PC' else '101a0'
        assert (result.returncode == 111 and result.stdout == b'' and
                result.stderr.startswith(f'FAIL {reason} pc={pc} n=1 '.encode())),result
print('PASS runner rejects invalid encodings, unmapped accesses and wrong syscall arguments')

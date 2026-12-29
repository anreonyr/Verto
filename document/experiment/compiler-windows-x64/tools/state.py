#!/usr/bin/env python3
"""Pass a JSON register/RAM sample to a Verto Windows state program."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import sys

from host import run

REGISTERS = struct.Struct("<32Q")
WINDOW = 4096
START = 0x02000000
BASE = START + WINDOW // 2
SIZE = REGISTERS.size + WINDOW
NAMES = tuple(f"x{i}" for i in range(32))


def number(value):
    if isinstance(value, str):
        value = int(value, 0)
    if type(value) is not int or not 0 <= value < 1 << 64:
        raise ValueError("expected an unsigned 64-bit integer")
    return value


def pack(initial):
    if not isinstance(initial, dict) or initial.keys() - {"registers", "memory", "memory_start"}:
        raise ValueError("expected registers, memory and/or memory_start")
    regs = [0] * 32
    regs[8] = BASE
    values = initial.get("registers", {})
    if not isinstance(values, dict) or values.keys() - set(NAMES):
        raise ValueError("expected a register map with keys x0 to x31")
    for name, value in values.items():
        regs[NAMES.index(name)] = number(value)
    if regs[0] or regs[8] != BASE:
        raise ValueError("x0 must be zero and x8 must be 0x02000800")
    payload = bytes.fromhex(initial.get("memory", "00" * 24))
    start = number(initial.get("memory_start", BASE))
    offset = start - START
    if offset < 0 or offset + len(payload) > WINDOW:
        raise ValueError("memory outside 0x02000000..0x02000fff")
    memory = bytearray(WINDOW)
    memory[offset:offset + len(payload)] = payload
    return REGISTERS.pack(*regs) + memory, start, len(payload)


def unpack(status, data, start, length):
    if len(data) != SIZE:
        raise ValueError(f"program returned {len(data)} bytes with status {status}, expected {SIZE}")
    values = REGISTERS.unpack_from(data)
    if values[0] or values[8] != BASE or values[10] != status or values[17] != 93:
        raise ValueError("invalid register or status in returned state")
    first = REGISTERS.size + start - START
    return {"status": status, "registers": {k: f"0x{v:016x}" for k, v in zip(NAMES, values)},
            "memory_start": f"0x{start:08x}", "memory": data[first:first + length].hex()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("initial", type=Path, nargs="?", help="JSON input, or use the default zero state")
    args = parser.parse_args()
    try:
        obj = json.loads(args.initial.read_text(encoding="utf-8-sig")) if args.initial else {}
        payload, start, length = pack(obj)
        status, output = run(args.exe, payload)
        print(json.dumps(unpack(status, output, start, length), indent=2))
        return status
    except (ValueError, OSError, TypeError, RuntimeError, subprocess.TimeoutExpired) as error:
        print("state error:", error, file=sys.stderr)
        return 125


if __name__ == "__main__":
    sys.exit(main())

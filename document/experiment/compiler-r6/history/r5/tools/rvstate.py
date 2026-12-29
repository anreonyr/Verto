#!/usr/bin/env python3
"""Execute a state-target ELF with supplied registers and ordinary RAM.

The only external effect is Linux exit (ecall 93). No source, symbols, expected
values or operation names are read. All addresses and branch targets come from
the image and state. A trace shows actual instruction words and memory traffic.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
from struct import unpack_from
import sys

MASK = (1 << 64) - 1
RW, WINDOW = 0x02000000, 4096
BASE = RW + WINDOW // 2


class Trap(ValueError):
    """Malformed image, unsupported instruction or illegal access."""


def sx(x, bits):
    sign = 1 << (bits - 1)
    return (x ^ sign) - sign


def read_elf(image):
    if (len(image) < 64 or image[:7] != b'\x7fELF\x02\x01\x01' or
            unpack_from('<HHI', image, 16) != (2, 243, 1)):
        raise Trap("expected RV64 little-endian executable")
    entry, ph = unpack_from('<QQ', image, 24)
    ehsize, stride, count = unpack_from('<HHH', image, 52)
    if (ehsize != 64 or stride != 56 or not 1 <= count <= 16 or
            ph < 64 or ph + count * stride > len(image) or entry & 3):
        raise Trap("invalid program headers or entry")
    code = None
    ram = False
    for i in range(count):
        kind, flags, off, addr, _, n, size, alignment = unpack_from('<IIQQQQQQ', image, ph + stride*i)
        if kind != 1:
            continue
        if (off+n > len(image) or size < n or addr+size > 1 << 64 or
                (alignment > 1 and (alignment & (alignment-1) or (off-addr) % alignment))):
            raise Trap("invalid load segment")
        if flags == 5 and addr <= entry < addr+n:
            code = (addr, image[off:off+n])
        elif flags == 6 and addr <= RW and RW+WINDOW <= addr+size and n == 0:
            ram = True
    if not code or not ram:
        raise Trap("missing executable entry or zero-initialized RAM")
    return entry, *code


@dataclass
class Run:
    status: int
    regs: list[int]
    memory: bytes
    steps: int
    trace: list[dict]

    def packet(self, start=BASE, size=24):
        pos = start - RW
        return dict(status=self.status, steps=self.steps,
                    registers={f'x{i}': f'0x{r:016x}' for i, r in enumerate(self.regs)},
                    memory=self.memory[pos:pos+size].hex(), trace=self.trace)


def execute(image: bytes, registers, memory, *, trace=False, limit=100_000):
    pc, base, code = read_elf(image)
    return execute_code(pc, base, code, registers, memory, trace=trace, limit=limit)


def execute_code(pc, base, code, registers, memory, *, trace=False, limit=100_000):
    """Run actual RV64I words, also used for isolated decoder checks."""
    r, mem, events = list(registers), bytearray(memory), []
    if len(r) != 32 or r[0] or any(type(v) is not int or not 0 <= v <= MASK for v in r):
        raise Trap("require 32 unsigned 64-bit registers, x0 zero")
    if r[8] != BASE:
        raise Trap("state ABI requires x8 = 0x02000800")
    if len(mem) != WINDOW:
        raise Trap("invalid RAM window")
    for steps in range(1, limit + 1):
        pos = pc - base
        if pos & 3 or pos < 0 or pos+4 > len(code):
            raise Trap(f"bad PC {pc:#x}")
        w = unpack_from('<I', code, pos)[0]
        op, d, f = w & 127, w >> 7 & 31, w >> 12 & 7
        a, b, mode = w >> 15 & 31, w >> 20 & 31, w >> 25
        k = sx(w >> 20, 12)
        x, y = r[a], r[b]
        v, dest, nxt = None, d, (pc+4) & MASK
        event = dict(pc=f'{pc:#x}', word=f'{w:08x}')
        if op == 0x13:
            if f == 0:
                name, v = 'addi', x+k
            elif f in (1, 5) and 0 <= k < 64:
                name, v = ('slli', x << k) if f == 1 else ('srli', x >> k)
            elif f == 7:
                name, v = 'andi', x & k
            elif f == 6:
                name, v = 'ori', x | k
            elif f == 4:
                name, v = 'xori', x ^ k
            else:
                raise Trap(f"unsupported immediate op {w:#x}")
            event['asm'] = f"{name} x{d},x{a},{k}"
        elif op == 0x33:
            options = {(0,0): ('add', x+y), (32,0): ('sub', x-y),
                       (0,4): ('xor', x^y), (0,5): ('srl', x >> (y & 63)), (0,6): ('or', x|y), (0,7): ('and', x&y)}
            if (mode, f) not in options:
                raise Trap(f"unsupported register op {w:#x}")
            name, v = options[mode, f]
            event['asm'] = f"{name} x{d},x{a},x{b}"
        elif op == 0x37:
            v = sx(w & ~4095, 32)
            event['asm'] = f"lui x{d},{w >> 12}"
        elif op in (3, 0x23):
            store = op == 0x23
            if f > (3 if store else 6):
                raise Trap(f"invalid memory op {w:#x}")
            if store:
                k = sx((mode << 5) | d, 12)
            width = 1 << (f & 3)
            addr = (x+k) & MASK
            i = addr - RW
            if addr % width or i < 0 or i+width > len(mem):
                raise Trap(f"unaligned or out of range {width}B at {addr:#x}")
            if store:
                name = ('sb', 'sh', 'sw', 'sd')[f]
                value = y & ((1 << (width*8))-1)
                mem[i:i+width] = value.to_bytes(width, 'little')
            else:
                name = ('lb', 'lh', 'lw', 'ld', 'lbu', 'lhu', 'lwu')[f]
                value = int.from_bytes(mem[i:i+width], 'little')
                v = sx(value, 8*width) if f < 4 else value
            event.update(asm=f"{name} x{b if store else d},{k}(x{a})",
                         access='write' if store else 'read', address=addr,
                         width=width, value=f'0x{value:0{2*width}x}')
        elif op == 0x63:
            delta = sx((w >> 31) << 12 | ((w >> 7) & 1) << 11 |
                       ((w >> 25) & 63) << 5 | ((w >> 8) & 15) << 1, 13)
            options = {0: ('beq', x == y), 1: ('bne', x != y),
                       4: ('blt', sx(x,64) < sx(y,64)), 5: ('bge', sx(x,64) >= sx(y,64)),
                       6: ('bltu', x < y), 7: ('bgeu', x >= y)}
            if f not in options:
                raise Trap(f"invalid branch {w:#x}")
            name, taken = options[f]
            if taken:
                nxt = (pc + delta) & MASK
            event.update(asm=f"{name} x{a},x{b},{delta}", taken=taken)
        elif op == 0x6f:
            delta = sx((w >> 31) << 20 | (w & 0xff000) | ((w >> 20) & 1) << 11 |
                       ((w >> 21) & 1023) << 1, 21)
            v, nxt = nxt, (pc+delta) & MASK
            event['asm'] = f"jal x{d},{delta}"
        elif op == 0x67 and f == 0:
            v, nxt = nxt, (x+k) & (MASK-1)
            event['asm'] = f"jalr x{d},{k}(x{a})"
        elif w == 0x73:
            if r[17] != 93:
                raise Trap(f"unsupported ecall {r[17]}")
            if trace:
                events.append(dict(event, asm='ecall', status=r[10] & 255))
            return Run(r[10] & 255, r, bytes(mem), steps, events)
        else:
            raise Trap(f"unhandled word {w:#x} at {pc:#x}")
        if v is not None and dest:
            r[dest] = v & MASK
            event['result'] = f'0x{r[dest]:016x}'
        if trace:
            events.append(event)
        pc = nxt
    raise Trap("instruction budget reached")


def parse_state(initial):
    regs = [0]*32
    regs[8] = BASE
    for key, value in initial.get('registers', {}).items():
        if key not in {f'x{i}' for i in range(32)}:
            raise Trap("bad register name")
        regs[int(key[1:])] = int(value, 0) if isinstance(value, str) else value
    payload = bytes.fromhex(initial.get('memory', '00'*24))
    start = initial.get('memory_start', regs[8])
    start = int(start, 0) if isinstance(start, str) else int(start)
    pos = start - RW
    if pos < 0 or pos+len(payload) > WINDOW:
        raise Trap("initial memory outside window")
    mem = bytearray(WINDOW)
    mem[pos:pos+len(payload)] = payload
    return regs, mem, start, len(payload)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('elf', type=Path)
    ap.add_argument('initial', type=Path, nargs='?', help='JSON with registers and memory')
    ap.add_argument('--trace', action='store_true')
    args = ap.parse_args()
    try:
        initial = json.loads(args.initial.read_text()) if args.initial else {}
        regs, mem, start, size = parse_state(initial)
        output = execute(args.elf.read_bytes(), regs, mem, trace=args.trace)
        print(json.dumps(output.packet(start, size), indent=2))
        return output.status
    except (ValueError, OSError, TypeError) as exc:
        print('rvstate error', exc, file=sys.stderr)
        return 125


if __name__ == '__main__':
    sys.exit(main())

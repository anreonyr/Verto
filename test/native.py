"""Shared native test boundary. Always check the uninstrumented process first."""
import subprocess
import struct

from host import COMPILER, HOST, WINDOWS, SUFFIX, save
from runtime.variant import OBSERVED

MAGIC = b"MZ" if HOST == WINDOWS else b"\x7fELF"


def run(image, data, *, timeout=120):
    return subprocess.run([image.resolve()], input=data, capture_output=True, timeout=timeout)


def metrics(result):
    if len(result.stderr) != 192:
        raise ValueError(result.args, result.returncode, result.stderr[:100])
    return struct.unpack("<24Q", result.stderr)


def failure(data, observer=OBSERVED):
    result = run(observer, data)
    if result.returncode != 1 or result.stdout:
        raise ValueError("unexpected observed result", result.returncode, result.stdout[:40])
    return metrics(result)[:5]


def marker(data):
    result = run(OBSERVED, data)
    if result.returncode != 1 or result.stdout:
        raise ValueError("unexpected observed result", result.returncode, result.stdout[:40])
    trace = metrics(result)
    # A source byte can be an ordinary heap list. Read its observed bit
    # identities without forcing anything while the failure is reported.
    leaves = trace[13:21]
    if all(bit in (0x3010000, 0x3010100) for bit in leaves):
        return sum((bit == 0x3010100) << i for i, bit in enumerate(leaves))
    for slot in reversed(trace[:5]):
        if 0x3000000 <= slot < 0x3010000 and slot % 256 == 0:
            return (slot >> 8) & 255
    return 0


def stream(image, data):
    child = run(image, data)
    status = child.returncode
    if status not in (0, 1) or (status and child.stdout) or child.stderr:
        raise ValueError(image, status, child.stdout[:60], child.stderr[:100])
    return status, child.stdout, marker(data) if status and image == COMPILER else -1


def compile_program(source):
    status, image, _ = stream(COMPILER, source)
    if status or not image.startswith(MAGIC):
        raise ValueError("failed to compile", source[:200])
    return image

#!/usr/bin/env python3
"""Exercise generated code on Linux, including failed I/O and mapping changes."""
from argparse import ArgumentParser
from array import array
import fcntl
import json
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
from tempfile import TemporaryDirectory
import termios
import time

from verify import ROOT, BUILD, elf, host
from differential import check, state

MIB = 1 << 20
COMPILER = BUILD / "G3"


def compile_example(folder, name):
    code, image = host.run(COMPILER, (ROOT / "examples" / (name + ".vt")).read_bytes())
    check(code == 0, "compile", name)
    elf.inspect(image)
    program = folder / name
    program.write_bytes(image)
    program.chmod(0o755)
    return program


def fragmented(program, data, chunk):
    # Wait for each fragment to be consumed before offering the next.
    # This also exercises the final read which detects EOF after a packet.
    with subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, bufsize=0) as child:
        try:
            pending = array("i", [0])
            limit = time.monotonic() + 20
            for offset in range(0, len(data), chunk):
                part = data[offset:offset + chunk]
                check(child.stdin.write(part) == len(part), "pipe write")
                while True:
                    fcntl.ioctl(child.stdin, termios.FIONREAD, pending, True)
                    if not pending[0]:
                        break
                    check(time.monotonic() < limit and child.poll() is None, "fragment took too long")
                    os.sched_yield()
            out, err = child.communicate(timeout=10)
            check(child.returncode == 0 and not err, "stream fragment", child.returncode)
            return out
        finally:
            if child.poll() is None:
                child.kill()


def constrained(program, data, ceiling):
    def limit():
        resource.setrlimit(resource.RLIMIT_AS, (ceiling * MIB, ceiling * MIB))
    p = subprocess.run([program], input=data, capture_output=True, preexec_fn=limit, timeout=15)
    return p.returncode, p.stdout


def error_paths(program, data):
    # The program owns the resulting exit code, including when a pipe
    # has no reader. A negative return code would mean signal delivery.
    bad = subprocess.run([program], stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
                         preexec_fn=lambda: os.close(0))
    check((bad.returncode, bad.stdout) == (1, b""), "closed stdin")
    with open("/dev/full", "wb") as full:
        p = subprocess.run([program], input=data, stdout=full, timeout=10)
        check(p.returncode == 1, "ENOSPC", p.returncode)
    reader, writer = os.pipe()
    os.close(reader)
    with os.fdopen(writer, "wb") as broken:
        p = subprocess.run([program], input=data, stdout=broken, timeout=10)
        check(p.returncode == 1, "EPIPE", p.returncode)


def trace(folder, program, data, *faults):
    log = folder / "calls.txt"
    cmd = ["strace", "-qq", "-o", log, "-e", "trace=mmap,mremap,rt_sigprocmask,read,write,exit"]
    for fault in faults:
        cmd.extend(["-e", "inject=" + fault + ":when=1"])
    p = subprocess.run([*cmd, program], input=data, capture_output=True, timeout=60)
    check(not p.stderr, "strace", p.stderr[:200])
    calls = log.read_text()
    check(calls.count("(INJECTED)") == len(faults), "fault did not fire", faults)
    return p.returncode, p.stdout, calls


def trace_tests(folder, echo, data, swap, packet, expected, require_move):
    check(shutil.which("strace"), "install strace for --trace")
    tests = []
    for exe, input_bytes, response in [(echo, data, data), (swap, packet, expected)]:
        status, out, _ = trace(folder, exe, input_bytes, "read:error=EINTR", "write:error=EINTR")
        check((status, out) == (0, response), "interrupted transfer", exe.name)
        tests.append(exe.name + " EINTR read/write")
        # The injected write reports one acknowledged byte without
        # writing it. The next real write must send exactly the suffix.
        status, out, _ = trace(folder, exe, input_bytes, "write:retval=1")
        check((status, out) == (0, response[1:]), "short write suffix", exe.name)
        tests.append(exe.name + " short write")
        for fault in ("read:error=EIO", "write:error=EIO", "write:retval=0", "read:retval=9999",
                      "write:retval=9999", "rt_sigprocmask:error=EINVAL"):
            status, out, _ = trace(folder, exe, input_bytes, fault)
            check((status, out) == (1, b""), "service rejection", exe.name, fault)
            tests.append(exe.name + " " + fault)
    growing = bytes(range(256)) * 1024
    for fault in ("mmap:error=ENOMEM", "mremap:error=ENOMEM"):
        status, out, _ = trace(folder, echo, growing, fault)
        check((status, out) == (1, b""), "allocation failure", fault)
        tests.append(fault)
    # Trace a full native compiler invocation, not just a small fixture.
    # Buffer-backed files keep the trace focused on mapping changes.
    log = folder / "mapping.txt"
    with (BUILD / "Verto.vt").open("rb") as src, (folder / "recompiled").open("wb") as dst:
        subprocess.run(["strace", "-qq", "-o", log, "-e", "trace=mmap,mremap", COMPILER],
                       stdin=src, stdout=dst, timeout=180, check=True)
    check((folder / "recompiled").read_bytes() == COMPILER.read_bytes(), "self-compile with remaps")
    lines = log.read_text().splitlines()
    check("PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS" in lines[0], "initial mapping")
    location = lines[0].split(" = ")[-1].strip()
    old_size = 33 * MIB
    growth = []
    for line in lines[1:]:
        entry = re.fullmatch(r"mremap\((0x[0-9a-f]+), (\d+), (\d+), MREMAP_MAYMOVE\)\s+= (0x[0-9a-f]+)", line)
        check(entry, "remap", line)
        before, old, new, after = entry.groups()
        check(before == location and int(old) == old_size and int(new) == 2 * old_size - 32 * MIB, "size", line)
        growth.append({"old_bytes": int(old), "new_bytes": int(new), "moved": before != after})
        old_size, location = int(new), after
    check(growth, "no remapping observed")
    if require_move:
        check(any(change["moved"] for change in growth), "kernel expanded every mapping in place")
    return {"service_cases": tests, "self_compile_growth": growth,
            "moves": sum(row["moved"] for row in growth)}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--trace", action="store_true", help="also use strace for interrupted and denied services")
    parser.add_argument("--require-move", action="store_true", help="require at least one actual mapping relocation")
    args = parser.parse_args()
    report = {}
    with TemporaryDirectory(dir=BUILD) as tmp:
        folder = Path(tmp)
        echo = compile_example(folder, "Identity")
        swap = compile_example(folder, "SwapRegisters")
        data = bytes(range(256)) + b"\x00\r\n\x1a\xff"
        packet, _, _ = state.pack(json.loads((ROOT / "examples/state.json").read_bytes()))
        status, expected = host.run(swap, packet)
        check(status == 0 and len(expected) == state.SIZE, "reference state")
        check(fragmented(echo, data, 3) == data and fragmented(swap, packet, 37) == expected, "short reads")
        error_paths(echo, data)
        error_paths(swap, packet)
        report["transport"] = ["short reads", "closed input", "/dev/full", "broken pipe"]
        check(constrained(echo, data, 32) == (1, b""), "initial allocation limit")
        check(constrained(echo, data, 36) == (0, data), "admitted initial mapping")
        check(constrained(echo, bytes(131072), 36) == (1, b""), "growth denied")
        check(constrained(swap, packet, 16) == (0, expected), "state must not require stream storage")
        report["address_space_limits_mib"] = {"initial_failure": 32, "growth_failure": 36, "state_success": 16}
        print("PASS Linux short reads, bad descriptors, ENOSPC, EPIPE and address-space limits", flush=True)
        if args.trace or args.require_move:
            report["trace"] = trace_tests(folder, echo, data, swap, packet, expected, args.require_move)
            print("PASS interrupted and denied services, compiler mapping moves", report["trace"]["moves"])
    report["result"] = "PASS"
    (BUILD / "kernel.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

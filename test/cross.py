"""Compare project selection and the observable behavior of all three targets."""
import os
from pathlib import Path
import subprocess
from struct import Struct
import tempfile

from machine import snapshots
from reproduce import frame
from targets import BUILD, RV, LINUX, WINDOWS, execute
from x64 import elf, pe
from x64.windows import WindowsFixture, check

BANK = Struct("<32Q")


def compile_for(name, source):
    compiler = BUILD / (name + ".elf")
    rc, data = execute(RV, compiler, source)
    check(rc == 0 and data, name, source[:100])
    if name == LINUX:
        elf.inspect(data)
    if name == WINDOWS:
        pe.inspect(data)
    return data


def compare_states(folder):
    binaries = {}
    count = 0

    def compile_all(source):
        reference = compile_for(RV, source)
        linux = compile_for(LINUX, source)
        windows = compile_for(WINDOWS, source)
        if reference in binaries:
            path, pe_image = binaries[reference]
            check((path.read_bytes(), pe_image) == (linux, windows), "inconsistent compilation")
        else:
            program = folder / str(len(binaries))
            program.write_bytes(linux)
            program.chmod(0o755)
            binaries[reference] = program, windows
        return reference

    def compare(reference, regs, memory, result):
        nonlocal count
        native, windows = binaries[reference]
        packet = BANK.pack(*regs) + memory
        expected = result.status, BANK.pack(*result.regs) + result.memory
        check(execute(LINUX, native, packet) == expected, native, count)
        trial = WindowsFixture(windows, packet)
        check(trial.run() == expected, "Windows", native, count)
        if count == 0:
            check(trial.accesses == [("read", 0, 8), ("read", 8, 8)], "old and new addresses")
            for end in (0, 38, 109):
                WindowsFixture(windows, packet, limit=43, eof=end).expect(*expected)
            for fault in ("ReadFile", "ReadFile-large", "WriteFile", "WriteFile-large", "WriteFile-zero"):
                WindowsFixture(windows, packet, fault=fault).expect(1, b"")
            WindowsFixture(windows, packet, deny=1).expect(1, b"")
        count += 1

    snapshots.verify(compile_all, compare=compare)
    print("PASS", count, "complete states per x64 system", flush=True)
    native, windows = next(iter(binaries.values()))
    for invalid in (bytes(4351), bytes(4353), bytes(4352)):
        check(execute(LINUX, native, invalid) == (1, b""), "Linux malformed state")
        WindowsFixture(windows, invalid).expect(1, b"")


def streams(folder):
    source = b"\nMain x => x\n"
    payload = bytes(range(256)) * 129
    for host in (RV, LINUX, WINDOWS):
        program = folder / host
        image = compile_for(host, source)
        program.write_bytes(image)
        program.chmod(0o755)
        check(execute(host, program, payload) == (0, payload), host, "binary stream")
    with open("/dev/full", "wb") as full:
        p = subprocess.run([folder / LINUX], input=payload, stdout=full, timeout=15)
        check(p.returncode == 1, "ENOSPC", p.returncode)
    reader, writer = os.pipe()
    os.close(reader)
    with os.fdopen(writer, "wb") as broken:
        p = subprocess.run([folder / LINUX], input=payload, stdout=broken, timeout=15)
        check(p.returncode == 1, "EPIPE", p.returncode)
    for end in (0, 38, 109):
        WindowsFixture(image, payload[:257], limit=7, eof=end).expect(0, payload[:257])
    for fault in ("ReadFile", "ReadFile-large", "WriteFile", "WriteFile-large", "WriteFile-zero"):
        WindowsFixture(image, payload, fault=fault).expect(1, b"")
    for n in range(1, 5):
        WindowsFixture(image, payload, deny=n).expect(1, b"")
    print("PASS binary streams, short transfers, EOF and Win64 failures", flush=True)


def dependencies():
    # Every compiler file belongs to at least one goal. No extra manifest.
    reads = {}
    for name in (RV, LINUX, WINDOWS):
        text = (BUILD / (name + ".log")).read_text()
        reads[name] = {line[5:] for line in text.splitlines() if line.startswith("read ")}
    files = {str(f) for root in ("Compiler", "Sequence") for f in Path(root).rglob("*.vt")}
    check(set.union(*reads.values()) == files, "unreachable sources", files - set.union(*reads.values()))
    for os_name, fmt, target, other in (("Linux", "ELF", LINUX, WINDOWS), ("Windows", "PE", WINDOWS, LINUX)):
        only = reads[target] - reads[other]
        expected = {f for f in files if f.startswith(("Compiler/Target/System/" + os_name + "/",
                                                      "Compiler/Target/Image/" + fmt + "/"))}
        check(only == expected, "target leakage", only ^ expected)
    print("PASS project inputs", {k: len(v) for k, v in reads.items()}, flush=True)


def bindings():
    # Keep the same script and all providers available. A missing file would
    # return a request with status 0, not the binding error required below.
    files = sorted(p for root in ("Compiler", "Sequence") for p in Path(root).rglob("*.vt"))
    inputs = b"".join(frame(str(p).encode()) + frame(p.read_bytes()) for p in files)
    script = Path("Build.vt").read_bytes() + b"""
Control ~ => Target ["ISA/X64", "ABI/X64", "System/Linux", "Image/ELF"]
WrongISA ~ => Target ["ISA/RV64I", "ABI/X64", "System/Linux", "Image/ELF"]
WrongABI ~ => Target ["ISA/X64", "ABI", "System/Linux", "Image/ELF"]
WrongSystem ~ => Target ["ISA/X64", "ABI/X64", "System/Windows", "Image/ELF"]
WrongImage ~ => Target ["ISA/X64", "ABI/X64", "System/Linux", "Image/PE"]
"""

    def build(goal):
        packet = b"\x01" + frame(goal) + frame(script) + inputs
        return execute(LINUX, BUILD / "verto", packet)

    check(build(b"Control") == (0, b"\x00" + (BUILD / "verto").read_bytes()), "control")
    for goal in (b"WrongISA", b"WrongABI", b"WrongSystem", b"WrongImage"):
        check(build(goal) == (1, b""), goal)
    print("PASS compatible control and four rejected target bindings", flush=True)


if __name__ == "__main__":
    dependencies()
    bindings()
    with tempfile.TemporaryDirectory(dir=BUILD) as temp:
        streams(Path(temp))
        compare_states(Path(temp))

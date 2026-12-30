"""Both hosts produce the same nine images. No foreign image is run."""
from hashlib import sha256
from pathlib import Path
from struct import unpack_from

from tool.bootstrap import (COMPILER, GOALS, HOST, LINUX, WINDOWS, RV,
                            execute, hosted, project, save)
from x64 import elf, pe


def riscv(image):
    """Inspect the emitted ELF and its entry, without interpreting instructions."""
    assert image[:16] == b"\x7fELF\2\1\1" + bytes(9)
    kind, machine, version, entry, ph, sh, flags, eh, size, count = unpack_from("<HHIQQQIHHH", image, 16)
    assert (kind, machine, version, ph, sh, flags, eh, size, count) == (2, 243, 1, 64, 0, 0, 64, 56, 2)
    assert unpack_from("<II6Q", image, ph) == (1, 5, 0, 65536, 65536, len(image), len(image), 4096)
    assert unpack_from("<II6Q", image, ph + size) == (1, 6, 0, 0x2000000, 0x2000000, 0, 0x1fe000000, 4096)
    start = entry - 65536
    assert 176 <= start < len(image) and start % 4 == len(image) % 4 == 0
    assert image[start] & 3 == 3
    return start


inspect = {LINUX: elf.inspect, WINDOWS: pe.inspect, RV: riscv}


def bindings(inputs):
    # Provide every file. Missing input must not masquerade as a rejected binding.
    from tool.bootstrap import record
    files = {p.as_posix() for folder in ("Compiler", "Sequence") for p in Path(folder).rglob("*.vt")}
    assert set.union(*inputs.values()) == files
    for os_name, fmt, target, other in (("Linux", "ELF", LINUX, WINDOWS), ("Windows", "PE", WINDOWS, LINUX)):
        expected = {f for f in files if f.startswith(("Compiler/Target/System/" + os_name + "/",
                                                      "Compiler/Target/Image/" + fmt + "/"))}
        assert inputs[target] - inputs[other] == expected
    print("PASS project inputs", {goal: len(keys) for goal, keys in inputs.items()})
    tail = b"".join(record(p.encode()) + record(Path(p).read_bytes()) for p in sorted(files))
    script = Path("Build.vt").read_bytes() + b"""
Control ~ => Target ["ISA/X64", "ABI/X64", "System/Linux", "Image/ELF"]
WrongISA ~ => Target ["ISA/RV64I", "ABI/X64", "System/Linux", "Image/ELF"]
WrongABI ~ => Target ["ISA/X64", "ABI", "System/Linux", "Image/ELF"]
WrongSystem ~ => Target ["ISA/X64", "ABI/X64", "System/Windows", "Image/ELF"]
WrongImage ~ => Target ["ISA/X64", "ABI/X64", "System/Linux", "Image/PE"]
"""
    from native import run
    for goal in (b"Control", b"WrongISA", b"WrongABI", b"WrongSystem", b"WrongImage"):
        p = run(COMPILER, b"\1" + record(goal) + record(script) + tail)
        expected = (0, b"\0" + hosted(LINUX).read_bytes()) if goal == b"Control" else (1, b"")
        assert (p.returncode, p.stdout) == expected, goal
    print("PASS compatible control and four rejected target bindings")


def matrix():
    packets, inputs = {}, {}
    for goal in GOALS:
        log = []
        image, packets[goal], _ = project(COMPILER, goal, log=log)
        inputs[goal] = {line[5:] for line in log}
        inspect[HOST](image)
        if goal == HOST:
            assert image == COMPILER.read_bytes()
        else:
            save(hosted(goal), image)
    bindings(inputs)
    digest = sha256()
    for target in GOALS:
        # Each process is a native compiler. The target selects the image
        # format, the project request selects the new compiler's backend.
        for goal in GOALS:
            reply = execute(hosted(target), packets[goal])
            assert reply[:1] == b"\0"
            image = reply[1:]
            inspect[target](image)
            if target == HOST:
                assert image == hosted(goal).read_bytes()
            digest.update(sha256(packets[goal]).digest())
            digest.update(sha256(image).digest())
            print(HOST, target, goal, len(image), sha256(image).hexdigest(), flush=True)
    print("PASS nine compiler images", digest.hexdigest())
    return digest.hexdigest()

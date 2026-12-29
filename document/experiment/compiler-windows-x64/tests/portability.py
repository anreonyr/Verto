#!/usr/bin/env python3
"""Reproduce both targets from both hosts, then exercise controlled source variants."""
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from differential import BUILD, R6, ROOT, check, host
import pe

WINDOWS = ROOT / "release/Verto.exe"
SOURCE = (ROOT / "release/Verto.vt").read_bytes()
EXAMPLES = ROOT / "examples"


def compile_pe(compiler, source, output):
    status, data = host.run(compiler, source)
    check(status == 0, "compilation", output.name, status)
    pe.inspect(data)
    output.write_bytes(data)
    return output


def variant(folder, name, edits):
    source = SOURCE
    for before, after in edits:
        check(source.count(before) == 1, name, "ambiguous change", before)
        source = source.replace(before, after)
    return compile_pe(WINDOWS, source, folder / (name + ".exe"))


def dual_host(folder):
    linux = R6 / "release"
    riscv = (linux / "Verto.vt").read_bytes()
    generator = compile_pe(WINDOWS, riscv, folder / "RV64.exe")
    hashes = {"RV64.exe": sha256(generator.read_bytes()).hexdigest()}
    for source, reference in [(riscv, linux / "Verto.elf"), (SOURCE, ROOT / "release/Windows.elf")]:
        status, image = host.run(generator, source)
        check(status == 0 and image == reference.read_bytes(), "reproducing", reference.name)
        hashes[reference.name] = sha256(image).hexdigest()
    hashes["Verto.exe"] = sha256(WINDOWS.read_bytes()).hexdigest()
    print("PASS Windows host regenerates both RV64I/Linux compiler images exactly", flush=True)
    return hashes


def variants(folder):
    echo = (EXAMPLES / "Identity.vt").read_bytes()
    swap = (EXAMPLES / "SwapRegisters.vt").read_bytes()
    reverse = (EXAMPLES / "Reverse.vt").read_bytes()
    small = variant(folder, "SinglePage", [
        (b"InitialRegion ~ => [0, 0, 16, 0, 0, 0, 0, 0]", b"InitialRegion ~ => [0, 16, 0, 0, 0, 0, 0, 0]"),
        (b"MaximumRegion ~ => [0, 0, 0, 240, 1, 0, 0, 0]", b"MaximumRegion ~ => [0, 16, 0, 0, 0, 0, 0, 0]"),
    ])
    echo_page = compile_pe(small, echo, folder / "LimitedIdentity.exe")
    check(host.run(echo_page, bytes(range(128))) == (0, bytes(range(128))), "full page")
    check(host.run(echo_page, bytes(range(129))) == (1, b""), "one slot over the limit")
    shallow = variant(folder, "Shallow", [
        (b"StackBound ~ => [0, 240, 255, 2]", b"StackBound ~ => [64, 32, 0, 2]"),
    ])
    plain = compile_pe(WINDOWS, reverse, folder / "Reverse.exe")
    limited = compile_pe(shallow, reverse, folder / "LimitedReverse.exe")
    check(host.run(limited, b"AB") == (0, b"BA"), "small call")
    data = bytes(range(32))
    check(host.run(plain, data) == (0, data[::-1]) and host.run(limited, data) == (1, b""), "stack limit")
    print("PASS exact heap boundary and non-tail recursion with a reduced stack", flush=True)
    broken = variant(folder, "BrokenJoin", [(b"[[x], [y]] => [[x : y]]", b"[[x], [y]] => ~")])
    check(host.run(broken, echo) == host.run(broken, swap) == (1, b""), "Core must execute on both paths")
    failed = variant(folder, "AbortAtStartup", [
        (b"Request [OpenRegion, [Refill], [AllocationFailure]]", b"Request [OpenRegion, [Abort], [AllocationFailure]]"),
    ])
    aborted = compile_pe(failed, echo, folder / "Aborted.exe")
    check(host.run(aborted, b"XYZ") == (1, b""), "stream startup must execute")
    normal_state = compile_pe(WINDOWS, swap, folder / "State.exe")
    same_state = compile_pe(failed, swap, folder / "SameState.exe")
    check(normal_state.read_bytes() == same_state.read_bytes(), "stream code in the state image")
    print("PASS Core and shared runtime negative controls", flush=True)
    return ["heap_boundary", "stack_limit", "core_join", "runtime_entry"]


def main():
    BUILD.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=BUILD) as temp:
        folder = Path(temp)
        result = {"hosts": dual_host(folder), "variants": variants(folder), "result": "PASS"}
    (BUILD / "portability.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

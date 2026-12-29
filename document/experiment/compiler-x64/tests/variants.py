"""Prove that the same x64 compiler can build RV64, and exercise controlled rule changes."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from differential import R6, check


def portability(target):
    build = target.root / "build"
    build.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=build) as temp:
        report = test_variants(target, Path(temp))
    (build / "portability.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def test_variants(target, folder):
    release = target.root / "release"
    examples = target.root / "examples"
    compiler = release / target.release
    original = (release / "Verto.vt").read_bytes()

    def compile_for_host(seed, source, name):
        output = folder / (name + target.suffix)
        status, image = target.run(seed, source)
        check(status == 0, name, "compilation", status)
        target.inspect(image)
        output.write_bytes(image)
        if target.format == "elf":
            output.chmod(0o755)
        return output

    def variant(name, edits):
        source = original
        for before, after in edits:
            check(source.count(before) == 1, name, "ambiguous change", before)
            source = source.replace(before, after)
        return compile_for_host(compiler, source, name)

    riscv = (R6 / "release/Verto.vt").read_bytes()
    generator = compile_for_host(compiler, riscv, "RV64")
    hashes = {generator.name: sha256(generator.read_bytes()).hexdigest()}
    for source, reference in [(riscv, R6 / "release/Verto.elf"), (original, release / target.cross.name)]:
        status, image = target.run(generator, source)
        check(status == 0 and image == reference.read_bytes(), "reproducing", reference.name)
        hashes[reference.name] = sha256(image).hexdigest()
    hashes[compiler.name] = sha256(compiler.read_bytes()).hexdigest()
    print("PASS x64 host regenerates both RV64I/Linux compiler images exactly", flush=True)

    echo = (examples / "Identity.vt").read_bytes()
    swap = (examples / "SwapRegisters.vt").read_bytes()
    reverse = (examples / "Reverse.vt").read_bytes()
    small = variant("SinglePage", [
        (b"InitialRegion ~ => [0, 0, 16, 0, 0, 0, 0, 0]", b"InitialRegion ~ => [0, 16, 0, 0, 0, 0, 0, 0]"),
        (b"MaximumRegion ~ => [0, 0, 0, 240, 1, 0, 0, 0]", b"MaximumRegion ~ => [0, 16, 0, 0, 0, 0, 0, 0]"),
    ])
    echo_page = compile_for_host(small, echo, "LimitedIdentity")
    check(target.run(echo_page, bytes(range(128))) == (0, bytes(range(128))), "full page")
    check(target.run(echo_page, bytes(range(129))) == (1, b""), "one slot over the limit")
    shallow = variant("Shallow", [
        (b"StackBound ~ => [0, 240, 255, 2]", b"StackBound ~ => [64, 32, 0, 2]"),
    ])
    plain = compile_for_host(compiler, reverse, "Reverse")
    limited = compile_for_host(shallow, reverse, "LimitedReverse")
    check(target.run(limited, b"AB") == (0, b"BA"), "small call")
    data = bytes(range(32))
    check(target.run(plain, data) == (0, data[::-1]) and target.run(limited, data) == (1, b""), "stack limit")
    print("PASS exact heap boundary and non-tail recursion with a reduced stack", flush=True)
    broken = variant("BrokenJoin", [(b"[[x], [y]] => [[x : y]]", b"[[x], [y]] => ~")])
    check(target.run(broken, echo) == target.run(broken, swap) == (1, b""), "Core must execute on both paths")
    failed = variant("AbortAtStartup", [
        (b"Request [OpenRegion, [Refill], [AllocationFailure]]", b"Request [OpenRegion, [Abort], [AllocationFailure]]"),
    ])
    aborted = compile_for_host(failed, echo, "Aborted")
    check(target.run(aborted, b"XYZ") == (1, b""), "stream startup must execute")
    normal_state = compile_for_host(compiler, swap, "State")
    same_state = compile_for_host(failed, swap, "SameState")
    check(normal_state.read_bytes() == same_state.read_bytes(), "stream code in the state image")
    print("PASS Core and shared runtime negative controls", flush=True)
    return {"hosts": hashes, "variants": ["heap_boundary", "stack_limit", "core_join", "runtime_entry"],
            "result": "PASS"}

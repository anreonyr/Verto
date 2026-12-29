"""Bootstrap an x64 compiler, compare its output to the cross compiler and run the results."""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Callable
from unittest.mock import patch

from differential import R6, SHARED, NativeCases, check, machine_trials, state
import mixed
from streams import stream_suites


@dataclass(frozen=True)
class Target:
    root: Path
    runner: str
    format: str
    suffix: str
    release: str
    cross: Path
    run: Callable
    inspect: Callable
    rebuild: Callable

    @property
    def compiler(self):
        return self.root / "build" / ("G3" + self.suffix)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def rv(guest, program, data):
    p = subprocess.run([guest, program], input=data, capture_output=True, timeout=180)
    check(p.returncode in (0, 1), "guest", p.returncode, p.stderr[:180])
    stats = json.loads(p.stderr)
    check(stats["status"] == p.returncode and stats["size"] == len(p.stdout), "guest stats", stats)
    return p.returncode, p.stdout


def bootstrap(target, check_release):
    root = target.root
    build = root / "build"
    paths = [build / (name + target.suffix) for name in ("G1", "G2", "G3", "direct")]
    hashes = {file.name: sha(file) for file in paths}
    check(len(set(hashes.values())) == 1, "cross and native generations", hashes)
    native = target.rebuild(target.compiler, build / "native")
    check(native.read_bytes() == target.compiler.read_bytes(), "native self-compilation")
    check((native.parent / "Verto.vt").read_bytes() == (build / "Verto.vt").read_bytes(), "native publication")
    paths.extend([target.cross, build / "Verto.vt"])
    pinned = {target.release: target.compiler, "Verto.vt": build / "Verto.vt", target.cross.name: target.cross}
    if check_release:
        for name, built in pinned.items():
            check((root / "release" / name).read_bytes() == built.read_bytes(), "release mismatch", name)
    keys = (root / "src/Modules").read_text(encoding="ascii").splitlines()
    check(len(keys) == len(set(keys)), "duplicate module")
    runtime = {"r6/Runtime/" + path.name for path in (R6 / "src/Runtime").glob("*.vt")}
    check({key for key in keys if "/Runtime/" in "/" + key} == runtime, "shared runtime")
    check(not any(k.startswith(("r6/Target/ISA/", "r6/Target/Image/")) for k in keys), "foreign backend module")
    check({k for k in keys if k.startswith("r6/Target/System/")} == {"r6/Target/System/Quota.vt"},
          "foreign system module")
    owned = {file.relative_to(root / "src").as_posix() for file in (root / "src").rglob("*.vt")}
    common = SHARED / "src"
    shared = {file.relative_to(common).as_posix() for file in common.rglob("*.vt")}
    check(not (owned & shared) and {k for k in keys if not k.startswith("r6/")} == owned | shared,
          "duplicate or unpublished target module")
    print("PASS cross bootstrap and native publication, G1 = G2 = G3 = direct", flush=True)
    return {"hashes": {p.name: sha(p) for p in paths}, "native_rebuild": sha(native),
            "pinned_release": check_release, "image": target.inspect(target.compiler.read_bytes()),
            "modules": len(keys), "shared_modules": sum(k.startswith("r6/") for k in keys),
            "x64_modules": len(shared), "target_modules": len(owned),
            "runtime_modules": len(runtime), "r6_seed": sha(R6 / "release/Verto.elf")}


class Suite:
    def __init__(self, args, folder):
        self.args = args
        self.target = args.target
        self.folder = folder
        self.counts = Counter()
        self.stream_exe = self.program("stream")
        self.elf = folder / "program.elf"

    def program(self, name):
        return self.folder / (name + self.target.suffix)

    def rv(self, program, data):
        return rv(self.args.guest, program, data)

    def compile_native(self, exe, src, error=None):
        status, code = self.target.run(self.target.compiler, src)
        check((status, code) == self.rv(self.target.cross, src), "cross/native mismatch", exe.name, src[:150])
        self.counts["cross_native_compilations"] += 1
        if error is not None:
            check(status == 1 and not code, "accepted", src[:120])
            if error:
                self.diagnostic(b"\2" + src, error.encode())
            self.counts["rejected_sources"] += 1
            return
        check(status == 0, exe.name, "native compiler rejected", src[:120])
        self.target.inspect(code)
        exe.write_bytes(code)
        if self.target.format == "elf":
            exe.chmod(0o755)
        self.counts[self.target.format + "_images_checked"] += 1
        return code

    def diagnostic(self, src, expected):
        check(self.rv(self.args.compiler, src) == self.rv(self.target.cross, src) == self.target.run(self.target.compiler, src) == (0, expected),
              "diagnostic", src[:150], expected[:100])
        self.counts["diagnostics"] += 1

    def stream(self, name, src, runs, pipes=False):
        status, code = self.rv(self.args.compiler, src)
        check(status == 0 and code.startswith(b"\x7fELF"), name, "r6 compilation", src[:160])
        self.elf.write_bytes(code)
        image = self.compile_native(self.stream_exe, src)
        self.counts["stream_programs"] += 1
        for data, want in runs:
            expected = (1, b"") if want is None else (0, want)
            reference = self.rv(self.elf, data)
            check(reference == expected, name, "r6 vs fixture", data[:48], reference[0], reference[1][:48])
            for pipe in ([False, True] if pipes else [False]):
                status, actual = self.target.run(self.stream_exe, data, pipe=pipe)
                check((status, actual) == reference, name, "x64 vs r6", len(data), data[:48],
                      status, actual[:48], len(actual), expected[0], expected[1][:48])
                self.counts["stream_runs"] += 1
                self.counts["pipe_runs"] += int(pipe)
        return image

    def reject_stream(self, name, src):
        check(self.rv(self.args.compiler, src) == (1, b""), name, "r6 accepted", src[:90])
        self.compile_native(self.stream_exe, src, "")
        self.counts["stream_rejections"] += 1

    def state_transport(self):
        swap = self.program("swap registers")
        self.compile_native(swap, (self.target.root / "examples/SwapRegisters.vt").read_bytes())
        initial = json.loads((self.target.root / "examples/state.json").read_bytes())
        packet, start, size = state.pack(initial)
        result = state.unpack(*self.target.run(swap, packet, pipe=True), start, size)
        regs = result["registers"]
        check((regs["x5"], regs["x6"], regs["x7"]) == tuple(initial["registers"][k] for k in ("x6", "x5", "x7"))
              and result["memory"] == initial["memory"], "sample state")
        for data in (b"", packet[:255], packet[:-1], packet + b"?", packet * 3,
                     b"\1" + packet[1:], packet[:64] + b"\x01" + packet[65:]):
            check(self.target.run(swap, data) == (1, b""), "malformed state accepted", len(data))
            self.counts["invalid_packets"] += 1
        for bad in ({"registers": {"x0": 1}}, {"registers": {"x8": 0}}, {"registers": {"x32": 1}},
                    {"registers": {"x6": "0x10000000000000000"}}, {"memory": "0"},
                    {"memory_start": state.START - 1}, {"memory_start": state.START + state.WINDOW - 2}):
            try:
                state.pack(bad)
            except ValueError:
                continue
            raise AssertionError(f"malformed sample accepted {bad}")
        print("PASS state transport, high words, malformed packets and JSON", flush=True)

    def state_suite(self):
        self.state_transport()
        cases = NativeCases(self)
        detail = {"cases": cases.run_suite(), "machine": machine_trials(self)}
        if self.args.full:
            # Use the supplied generator, changing only how programs are launched.
            samples = NativeCases(self)
            with patch.object(mixed, "Tests", return_value=samples), patch.object(
                    sys, "argv", ["mixed", str(self.args.guest), str(self.args.compiler), "--seed", str(self.args.seed)]):
                mixed.main()
            detail["mixed"] = {"sources": len(samples.items), "runs": samples.count, "rejected": samples.rejected}
        detail["total_runs"] = sum(item["runs"] for item in detail.values())
        print("PASS", detail["total_runs"], "complete x64 state comparisons", flush=True)
        return detail


def verify(target):
    build = target.root / "build"
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--check-release", action="store_true")
    parser.add_argument("--seed", type=int, default=20261229)
    parser.add_argument("--rounds", type=int)
    parser.add_argument("--report", type=Path, default=build / "report.json")
    args = parser.parse_args()
    args.target = target
    args.guest = build / "guest"
    args.compiler = R6 / "release/Verto.elf"
    if args.rounds is None:
        args.rounds = 32 if args.full else 4
    check(args.rounds >= 4 and args.seed != 42, "use >= 4 rounds and a seed different from 42")
    report = {"runner": target.runner, "full": args.full, "seed": args.seed, "rounds": args.rounds,
              "bootstrap": bootstrap(target, args.check_release)}
    with TemporaryDirectory(dir=build) as temp:
        suite = Suite(args, Path(temp))
        stream_suites(suite)
        report["state"] = suite.state_suite()
        report["checks"] = dict(suite.counts)
    report["result"] = "PASS"
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS", report["checks"], "report", args.report)

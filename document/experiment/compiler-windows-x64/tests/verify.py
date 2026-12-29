#!/usr/bin/env python3
"""Prove Windows bootstrap, run PE programs and compare them with the r6 target."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from differential import BUILD, R6, ROOT, WindowsCases, check, host, machine_trials, state
import mixed
import pe
import rebuild
from streams import stream_suites

WINDOWS = BUILD / "G3.exe"
CROSS = BUILD / "Windows.elf"


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def rv(program, data):
    p = subprocess.run([BUILD / "guest", program], input=data, capture_output=True, timeout=180)
    check(p.returncode in (0, 1), "guest", p.returncode, p.stderr[:180])
    stats = json.loads(p.stderr)
    check(stats["status"] == p.returncode and stats["size"] == len(p.stdout), "guest stats", stats)
    return p.returncode, p.stdout


def bootstrap(check_release):
    paths = [BUILD / name for name in ("G1.exe", "G2.exe", "G3.exe", "direct.exe")]
    hashes = {file.name: sha(file) for file in paths}
    check(len(set(hashes.values())) == 1, "cross and native generations", hashes)
    native = rebuild.rebuild(WINDOWS, BUILD / "native", check=True)
    check((native.parent / "Verto.vt").read_bytes() == (BUILD / "Verto.vt").read_bytes(), "native publication")
    paths.extend([CROSS, BUILD / "Verto.vt"])
    pinned = {"Verto.exe": WINDOWS, "Verto.vt": BUILD / "Verto.vt", "Windows.elf": CROSS}
    if check_release:
        for name, built in pinned.items():
            check((ROOT / "release" / name).read_bytes() == built.read_bytes(), "release mismatch", name)
    keys = (ROOT / "src/Modules").read_text(encoding="ascii").splitlines()
    runtime = {"r6/Runtime/" + path.name for path in (R6 / "src/Runtime").glob("*.vt")}
    check({key for key in keys if "/Runtime/" in "/" + key} == runtime, "shared runtime")
    check(not any(k.startswith(("r6/Target/ISA/", "r6/Target/Image/", "r6/Target/System/Linux")) for k in keys),
          "foreign backend module")
    owned = {file.relative_to(ROOT / "src").as_posix() for file in (ROOT / "src").rglob("*.vt")}
    common = ROOT.parent / "compiler-x64/src"
    shared = {file.relative_to(common).as_posix() for file in common.rglob("*.vt")}
    check(not (owned & shared) and {k for k in keys if not k.startswith("r6/")} == owned | shared,
          "duplicate or unpublished target module")
    print("PASS cross bootstrap and Windows-only publication, G1 = G2 = G3 = direct", flush=True)
    return {"hashes": {p.name: sha(p) for p in paths}, "native_rebuild": sha(native),
            "pinned_release": check_release, "image": pe.inspect(WINDOWS.read_bytes()),
            "modules": len(keys), "shared_modules": sum(k.startswith("r6/") for k in keys),
            "runtime_modules": len(runtime), "r6_seed": sha(R6 / "release/Verto.elf")}


class Suite:
    def __init__(self, args, folder):
        self.args = args
        self.folder = folder
        self.counts = Counter()
        self.stream_exe = folder / "stream.exe"
        self.elf = folder / "program.elf"

    def windows(self, exe, src, error=None):
        status, code = host.run(WINDOWS, src)
        check((status, code) == rv(CROSS, src), "cross/native mismatch", exe.name, src[:150])
        self.counts["cross_native_compilations"] += 1
        if error is not None:
            check(status == 1 and not code, "accepted", src[:120])
            if error:
                self.diagnostic(b"\2" + src, error.encode())
            self.counts["rejected_sources"] += 1
            return
        check(status == 0, exe.name, "Windows rejected", src[:120])
        pe.inspect(code)
        exe.write_bytes(code)
        self.counts["pe_images_checked"] += 1
        return code

    def diagnostic(self, src, expected):
        check(rv(self.args.compiler, src) == rv(CROSS, src) == host.run(WINDOWS, src) == (0, expected),
              "diagnostic", src[:150], expected[:100])
        self.counts["diagnostics"] += 1

    def stream(self, name, src, runs, pipes=False):
        status, code = rv(self.args.compiler, src)
        check(status == 0 and code.startswith(b"\x7fELF"), name, "r6 compilation", src[:160])
        self.elf.write_bytes(code)
        image = self.windows(self.stream_exe, src)
        self.counts["stream_programs"] += 1
        for data, want in runs:
            expected = (1, b"") if want is None else (0, want)
            reference = rv(self.elf, data)
            check(reference == expected, name, "r6 vs fixture", data[:48], reference[0], reference[1][:48])
            for pipe in ([False, True] if pipes else [False]):
                status, actual = host.run(self.stream_exe, data, pipe=pipe)
                check((status, actual) == reference, name, "Windows vs r6", len(data), data[:48],
                      status, actual[:48], len(actual), expected[0], expected[1][:48])
                self.counts["stream_runs"] += 1
                self.counts["pipe_runs"] += int(pipe)
        return image

    def reject_stream(self, name, src):
        check(rv(self.args.compiler, src) == (1, b""), name, "r6 accepted", src[:90])
        self.windows(self.stream_exe, src, "")
        self.counts["stream_rejections"] += 1

    def state_transport(self):
        swap = self.folder / "swap registers.exe"
        self.windows(swap, (ROOT / "examples/SwapRegisters.vt").read_bytes())
        initial = json.loads((ROOT / "examples/state.json").read_bytes())
        packet, start, size = state.pack(initial)
        result = state.unpack(*host.run(swap, packet, pipe=True), start, size)
        regs = result["registers"]
        check((regs["x5"], regs["x6"], regs["x7"]) == tuple(initial["registers"][k] for k in ("x6", "x5", "x7"))
              and result["memory"] == initial["memory"], "sample state")
        for data in (b"", packet[:255], packet[:-1], packet + b"?", packet * 3,
                     b"\1" + packet[1:], packet[:64] + b"\x01" + packet[65:]):
            check(host.run(swap, data) == (1, b""), "malformed state accepted", len(data))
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
        cases = WindowsCases(self.args, self.folder, self.windows)
        detail = {"cases": cases.run_suite(), "machine": machine_trials(self.args, self.folder, self.windows)}
        if self.args.full:
            # Use the supplied generator, changing only how programs are launched.
            samples = WindowsCases(self.args, self.folder, self.windows)
            with patch.object(mixed, "Tests", return_value=samples), patch.object(
                    sys, "argv", ["mixed", str(self.args.guest), str(self.args.compiler), "--seed", str(self.args.seed)]):
                mixed.main()
            detail["mixed"] = {"sources": len(samples.items), "runs": samples.count, "rejected": samples.rejected}
        detail["total_runs"] = sum(item["runs"] for item in detail.values())
        print("PASS", detail["total_runs"], "complete Windows state comparisons", flush=True)
        return detail


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--check-release", action="store_true")
    parser.add_argument("--seed", type=int, default=20261229)
    parser.add_argument("--rounds", type=int)
    parser.add_argument("--report", type=Path, default=BUILD / "report.json")
    args = parser.parse_args()
    args.guest = BUILD / "guest"
    args.compiler = R6 / "release/Verto.elf"
    if args.rounds is None:
        args.rounds = 32 if args.full else 4
    check(args.rounds >= 4 and args.seed != 42, "use >= 4 rounds and a seed different from 42")
    runner = host.launcher()
    name = subprocess.check_output([*runner, "--version"], text=True).strip() if runner else "Windows"
    report = {"runner": name, "full": args.full, "seed": args.seed, "rounds": args.rounds,
              "bootstrap": bootstrap(args.check_release)}
    with TemporaryDirectory(dir=BUILD) as temp:
        suite = Suite(args, Path(temp))
        stream_suites(suite)
        report["state"] = suite.state_suite()
        report["checks"] = dict(suite.counts)
    report["result"] = "PASS"
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS", report["checks"], "report", args.report)


if __name__ == "__main__":
    main()

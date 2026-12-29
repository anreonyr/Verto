#!/usr/bin/env python3
"""Compile each backend on each host, then run every resulting compiler."""
from argparse import ArgumentParser
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from verify import BUILD, ROOT, host
from differential import R6, check
import elf

RV = "linux-rv64"
LINUX = "linux-x64"
WINDOWS = "windows-x64"


def compile_on(platform, compiler, source, wine):
    if platform == LINUX:
        status, data = host.run(compiler, source)
        check(status == 0, platform, compiler.name, status)
        return data
    cmd = [BUILD / "guest", compiler] if platform == RV else [wine, compiler]
    with tempfile.TemporaryFile() as err, tempfile.TemporaryFile() as src, tempfile.TemporaryFile() as dst:
        src.write(source)
        src.seek(0)
        process = subprocess.run(cmd, stdin=src, stdout=dst, stderr=err, timeout=240)
        err.seek(0)
        check(process.returncode == 0, platform, compiler.name, process.returncode, err.read(256))
        dst.seek(0)
        return dst.read()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--windows", action="store_true", help="include the Windows release and run its compilers with Wine")
    args = parser.parse_args()
    releases = {LINUX: ROOT / "release", RV: R6 / "release"}
    seeds = {LINUX: releases[LINUX] / "verto", RV: releases[RV] / "Verto.elf"}
    pinned = {(RV, LINUX): releases[LINUX] / "LinuxX64.elf"}
    wine = None
    if args.windows:
        releases[WINDOWS] = ROOT.parent / "compiler-windows-x64/release"
        seeds[WINDOWS] = releases[WINDOWS] / "Verto.exe"
        pinned[RV, WINDOWS] = releases[WINDOWS] / "Windows.elf"
        wine = os.environ.get("WINE") or shutil.which("wine64") or shutil.which("wine")
        check(wine, "set WINE to the path to your Wine executable")
    pinned.update({(platform, platform): seed for platform, seed in seeds.items()})
    sources = {system: (folder / "Verto.vt").read_bytes() for system, folder in releases.items()}
    folder = BUILD / "matrix"
    folder.mkdir(parents=True, exist_ok=True)
    binaries, results = {}, []
    # A compiler built by host h from target t's source executes on h
    # and emits the native format for t, even if h and t differ.
    for h, t in product(releases, repeat=2):
        image = compile_on(h, seeds[h], sources[t], wine)
        if h == LINUX:
            elf.inspect(image)
        if (h, t) in pinned:
            check(image == pinned[h, t].read_bytes(), "pinned compiler", h, t)
        name = f"{h}-to-{t}" + (".exe" if h == WINDOWS else "")
        output = folder / name
        output.write_bytes(image)
        if h == LINUX:
            output.chmod(0o755)
        binaries[h, t] = output
        print("built", name, len(image), flush=True)
    for (h, t), compiler in binaries.items():
        for s, source in sources.items():
            actual = compile_on(h, compiler, source, wine)
            check(actual == binaries[t, s].read_bytes(), "host-dependent output", h, t, s)
            results.append({"host": h, "target": t, "input": s, "sha256": sha256(actual).hexdigest()})
        print("PASS", compiler.name, "reproduces every target-hosted compiler", flush=True)
    report = {"result": "PASS", "hosts": list(releases), "compilers": len(binaries),
              "checks": len(results), "results": results}
    (BUILD / "matrix.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS", len(binaries), "compilers,", len(results), "byte comparisons")


if __name__ == "__main__":
    main()

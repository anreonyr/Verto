#!/usr/bin/env python3
"""Run the shared x64 suite with the Linux kernel and ELF reader."""
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
sys.path[:0] = [str(ROOT / "tools"), str(ROOT.parent / "compiler-x64/tests")]
import host
import elf
from suite import Target, verify


def native_build(seed, folder):
    subprocess.run(["sh", ROOT / "tools/rebuild.sh", seed, folder, "--check"], check=True, timeout=180)
    return folder / "G3"


def target():
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        sys.exit("Run this suite on x86-64 Linux. Cross compilation only needs make cross.")
    label = f"{platform.system()} {platform.release()} {platform.machine()}"
    return Target(ROOT, label, "elf", "", "verto", BUILD / "LinuxX64.elf",
                  host.run, elf.inspect, native_build)


if __name__ == "__main__":
    verify(target())

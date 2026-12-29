#!/usr/bin/env python3
"""Plug the Windows launcher and PE validator into the shared x64 suite."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
sys.path[:0] = [str(ROOT / "tools"), str(ROOT.parent / "compiler-x64/tests")]
import host
import pe
import rebuild
from suite import Target, verify


def native_build(seed, folder):
    return rebuild.rebuild(seed, folder, check=True)


def target():
    runner = host.launcher()
    label = subprocess.check_output([*runner, "--version"], text=True).strip() if runner else "Windows"
    return Target(ROOT, label, "pe", ".exe", "Verto.exe", BUILD / "Windows.elf",
                  host.run, pe.inspect, native_build)


if __name__ == "__main__":
    verify(target())

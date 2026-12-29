#!/usr/bin/env python3
"""Create reproducible Linux binary and source kits with executable permissions."""
from argparse import ArgumentParser
import gzip
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "compiler-x64/tools"))
from distribution import SHARED, add_dependencies, include, manifest, verify_release

NAME = "Verto-Linux-x64"
EXAMPLES = ["examples/*.vt", "examples/*.bin", "examples/*.state", "examples/state.json"]


def binaries():
    files = {"README.md": (ROOT / "docs/Quickstart.md").read_bytes()}
    include(ROOT / "release", files, ["verto", "Verto.vt"])
    include(ROOT, files, ["verify.sh", "tools/host.py", "tools/state.py", *EXAMPLES])
    include(SHARED, files, ["tools/state_packet.py"])
    return files


def cross_compilers():
    subprocess.run(["sh", ROOT / "tools/targets.sh"], check=True)
    files = binaries()
    include(ROOT / "build/targets", files, ["verto-windows-x64", "verto-linux-rv64"])
    files["README.md"] += b"\n" + (ROOT / "docs/Targets.md").read_bytes()
    return files


def sources():
    target = {}
    include(ROOT, target, [
        ".gitattributes", ".gitignore", "README.md", "Makefile", "verify.sh",
        "src/Modules", "src/**/*.vt", "docs/*.md", "tools/*.py", "tools/*.sh",
        "tests/*.py", "release/verto", "release/Verto.vt", "release/LinuxX64.elf",
        "release/SHA256SUMS", *EXAMPLES,
    ])
    files = {"compiler-linux-x64/" + key: data for key, data in target.items()}
    add_dependencies(files)
    # Only these three Windows artifacts are needed by the optional
    # cross-target builds and matrix. Linux bootstrap does not use them.
    include(ROOT.parent, files, ["compiler-windows-x64/release/" + name for name in
                                 ("Verto.vt", "Verto.exe", "Windows.elf")])
    files["README.md"] = ("# Verto Linux x86-64 源码\n\n"
        "请保留四个目录的相对位置。进入 [compiler-linux-x64](compiler-linux-x64/README.md)，"
        "执行 make native 或 make check-release。compiler-x64 包含共享后端和测试。"
        "compiler-r6 包含重建和验证所需的基线。compiler-windows-x64 提供可选交叉编译和三平台测试使用的发行文件。\n").encode()
    return files


def archive(directory, name, files):
    files["SHA256SUMS"] = manifest(files)
    path = directory / (name + ".tar.gz")
    with path.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for key, data in sorted(files.items()):
                info = tarfile.TarInfo(name + "/" + key)
                executable = Path(key).name in {"verto", "verto-windows-x64", "verto-linux-rv64"}
                executable = executable or key.endswith(".sh")
                info.mode = 0o755 if executable else 0o644
                info.size = len(data)
                tar.addfile(info, BytesIO(data))
    with tarfile.open(path, "r:gz") as tar:
        for key, data in files.items():
            member = tar.getmember(name + "/" + key)
            native = data.startswith(b"\x7fELF") and data[18:20] == b"\x3e\x00"
            if (native or data.startswith(b"#!/bin/sh")) and member.mode != 0o755:
                raise ValueError(f"missing execute permission for {key}")
            if tar.extractfile(member).read() != data:
                raise ValueError(f"archive verification failed for {key}")
    print(sha256(path.read_bytes()).hexdigest(), path.name, len(files), "files")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build/dist")
    parser.add_argument("--cross", action="store_true", help="build the Linux-hosted multi-target kit")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    verify_release(ROOT)
    if args.cross:
        archive(args.out, NAME + "-cross", cross_compilers())
    else:
        archive(args.out, NAME, binaries())
        archive(args.out, NAME + "-source", sources())

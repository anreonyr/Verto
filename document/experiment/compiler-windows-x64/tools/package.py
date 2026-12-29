#!/usr/bin/env python3
"""Package the Windows tools and a source tree with the required r6 inputs."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "compiler-x64/tools"))
from distribution import add_dependencies, include, manifest, verify_release

NAME = "Verto-Windows-x64"


def windows():
    files = {"README.md": (ROOT / "docs/Quickstart.md").read_bytes()}
    include(ROOT / "release", files, ["Verto.exe", "Verto.vt"])
    include(ROOT.parent / "compiler-x64", files, ["tools/state_packet.py"])
    include(ROOT, files, ["verify.cmd", "examples/*.vt", "examples/*.bin", "examples/state.json",
                          "tools/host.py", "tools/state.py"])
    return files


def source():
    target = {}
    include(ROOT, target, [
        ".gitattributes", ".gitignore", "README.md", "Makefile", "verify.cmd",
        "src/Modules", "src/**/*.vt", "examples/*.vt", "examples/*.bin", "examples/state.json",
        "docs/*.md", "tools/*.py", "tools/*.sh", "tests/*.py", "release/Verto.exe",
        "release/Verto.vt", "release/Windows.elf", "release/SHA256SUMS",
    ])
    files = {"compiler-windows-x64/" + key: data for key, data in target.items()}
    add_dependencies(files)
    files["README.md"] = ("# Verto Windows x86-64 源码\n\n"
        "请保留三个相邻目录。进入 [compiler-windows-x64](compiler-windows-x64/README.md) 构建或测试。"
        "Windows 可运行 verify.cmd，也可用 py -3 tools\\rebuild.py --check 从模块重建。"
        "Linux 可运行 make check-release。compiler-r6 仅包含本目标需要的共享源码、种子、工具与测试数据。\n").encode()
    return files


def archive(out, name, files):
    files["SHA256SUMS"] = manifest(files)
    path = out / (name + ".zip")
    with ZipFile(path, "w") as z:
        for key, data in sorted(files.items()):
            record = ZipInfo(name + "/" + key, (2026, 1, 1, 0, 0, 0))
            record.create_system = 3
            record.external_attr = (0o100755 if key.endswith((".sh", ".exe")) else 0o100644) << 16
            z.writestr(record, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(path) as z:
        if z.testzip() is not None or len(files) != len(z.namelist()):
            raise ValueError("archive verification failed")
    print(sha256(path.read_bytes()).hexdigest(), path.name, len(files), "files")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build/dist")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    verify_release(ROOT)
    archive(args.out, NAME, windows())
    archive(args.out, NAME + "-source", source())

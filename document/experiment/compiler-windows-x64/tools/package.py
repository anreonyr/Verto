#!/usr/bin/env python3
"""Package the Windows tools and a source tree with the required r6 inputs."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
R6 = ROOT.parent / "compiler-r6"
NAME = "Verto-Windows-x64"


def include(folder, files, patterns):
    for pattern in patterns:
        entries = sorted(folder.glob(pattern))
        if not entries:
            raise FileNotFoundError(folder / pattern)
        for path in entries:
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"expected a regular file: {path}")
            key = path.relative_to(folder).as_posix()
            raw = path.read_bytes()
            if key.endswith(".cmd"):
                raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            files[key] = raw


def windows():
    files = {"README.md": (ROOT / "docs/Quickstart.md").read_bytes()}
    include(ROOT / "release", files, ["Verto.exe", "Verto.vt"])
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
    r6 = {}
    include(R6, r6, [
        "src/Modules", "src/**/*.vt", "release/Verto.elf", "release/Verto.vt",
        "tools/Guest.c", "tools/Observe.h", "tools/Buffer.h", "tools/Publish.vt",
        "tests/runtime/FreeList.vt", "history/r5/examples/**/*.vt", "history/r5/targets/*.vt",
        "history/r5/targets/*.json", "history/r5/targets/maze.txt", "history/r5/work/tests/*.vt",
        "history/r5/work/tests/*.json", "history/r5/accept/machine_cases.py", "history/r5/accept/example.json",
        "history/r5/tools/rvstate.py", "history/r5/tests/trees.py", "history/r5/tests/mixed.py",
        "history/r5/tests/frontend.py", "history/r5/tests/state_cases.py", "history/r5/tests/machine.py",
    ])
    files = {"compiler-windows-x64/" + key: data for key, data in target.items()}
    common = {}
    include(ROOT.parent / "compiler-x64", common, ["src/**/*.vt", "tools/cross.mk", "tools/publish.sh"])
    files.update({"compiler-x64/" + key: data for key, data in common.items()})
    files.update({"compiler-r6/" + key: data for key, data in r6.items()})
    files["README.md"] = ("# Verto Windows x86-64 源码\n\n"
        "请保留三个相邻目录。进入 [compiler-windows-x64](compiler-windows-x64/README.md) 构建或测试。"
        "Windows 可运行 verify.cmd，也可用 py -3 tools\\rebuild.py --check 从模块重建。"
        "Linux 可运行 make check-release。compiler-r6 仅包含本目标需要的共享源码、种子、工具与测试数据。\n").encode()
    return files


def archive(out, name, files):
    lines = [f"{sha256(data).hexdigest()}  {key}\n" for key, data in sorted(files.items())]
    files["SHA256SUMS"] = "".join(lines).encode()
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
    for entry in (ROOT / "release/SHA256SUMS").read_text().splitlines():
        expected, name = entry.split(maxsplit=1)
        if sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"release hash mismatch: {name}")
    archive(args.out, NAME, windows())
    archive(args.out, NAME + "-source", source())

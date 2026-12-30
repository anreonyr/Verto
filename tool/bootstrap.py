"""Build three generations in a trusted Verto source tree. Python 3.9+."""
import argparse
from hashlib import sha256
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def record(data):
    return str(len(data)).encode("ascii") + b":" + data + b","


def source(key):
    # Accept only the source keys needed by the bootstrap and example.
    name = key.decode("ascii")
    pattern = r"(?:[A-Za-z_][A-Za-z0-9_]*/)+[A-Za-z_][A-Za-z0-9_-]*\.vt"
    if name != "Build.vt" and not re.fullmatch(pattern, name):
        raise ValueError("invalid source key", name)
    path = ROOT
    for part in name.split("/"):
        path /= part
        info = path.lstat()
        attrs = getattr(info, "st_file_attributes", 0)
        if stat.S_ISLNK(info.st_mode) or attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("linked source", path)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("expected regular file", path)
    return path.read_bytes()


def project(compiler, goal):
    request = bytearray(b"\x01" + record(goal.encode("ascii")) + record(source(b"Build.vt")))
    # No saved transcript. Each compiler asks for its own dependencies.
    seen = set()
    batches = []
    while True:
        reply = execute(compiler, request)
        if reply.startswith(b"\x00") and len(reply) > 1:
            return reply[1:], request, batches
        if reply.startswith(b"\x02"):
            raise ValueError("bootstrap does not execute project generators")
        if not reply.startswith(b"\x01") or not reply.endswith(b"\x00"):
            raise ValueError("invalid project reply", reply[:32])
        keys = reply[1:-1].split(b"\x00")
        batches.append(len(keys))
        for key in keys:
            if key in seen:
                raise ValueError("repeated request", key)
            seen.add(key)
            request.extend(record(key) + record(source(key)))


def execute(program, data):
    return subprocess.run([str(program)], input=data, stdout=subprocess.PIPE,
                          check=True, timeout=900).stdout


def selfhost(goal, verify):
    windows = goal == "WindowsX64"
    name = "Verto.exe" if windows else "verto"
    compiler = ROOT / "tool" / ("seed-windows-x64.exe" if windows else "seed-linux-x64")
    seed = compiler.read_bytes()
    out = ROOT / "build" / goal
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as work:
        work = Path(work)
        for i in range(1, 4):
            image, packet, batches = project(compiler, goal)
            if i == 1:
                first = image, packet
            elif first != (image, packet):
                raise ValueError("image or input changed", i)
            compiler = work / f"g{i}" / name
            compiler.parent.mkdir()
            compiler.write_bytes(image)
            compiler.chmod(0o755)
            print(f"{goal} G{i} {batches} {len(image)} B {sha256(image).hexdigest()}", flush=True)
        if verify and seed != image:
            raise ValueError("seed differs from G3")
        program, _, _ = project(compiler, "Reverse")
        example = work / ("Reverse.exe" if windows else "Reverse")
        example.write_bytes(program)
        example.chmod(0o755)
        payload = bytes(range(256)) * 3 + b"otreV"
        if execute(example, payload) != payload[::-1]:
            raise ValueError("Reverse failed")
        compiler.replace(out / name)
        print("PASS G1 = G2 = G3, identical inputs, binary Reverse. Seed matches:", seed == image)
        print(out / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="require G3 to match the seed")
    args = parser.parse_args()
    goal = {"linux": "LinuxX64", "win32": "WindowsX64"}.get(sys.platform)
    if not goal or platform.machine().lower() not in ("x86_64", "amd64"):
        sys.exit("Expected Windows or Linux x86-64")
    selfhost(goal, args.verify)

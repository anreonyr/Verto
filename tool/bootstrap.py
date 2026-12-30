"""Native Verto bootstrap and project transport for trusted source trees."""
import argparse
from hashlib import sha256
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
LINUX, WINDOWS, RV = "LinuxX64", "WindowsX64", "RV64I"
GOALS = (LINUX, WINDOWS, RV)
HOST = {"linux": LINUX, "win32": WINDOWS}.get(sys.platform)
if not HOST or platform.machine().lower() not in ("x86_64", "amd64"):
    sys.exit("Expected Windows or Linux x86-64")
SUFFIX = ".exe" if HOST == WINDOWS else ""
SEED = ROOT / "tool" / ("seed-windows-x64.exe" if SUFFIX else "seed-linux-x64")
OUT = ROOT / "build" / HOST
COMPILER = OUT / ("Verto.exe" if SUFFIX else "verto")


def record(data):
    return str(len(data)).encode("ascii") + b":" + data + b","


def source(root, key):
    name = key.decode("ascii")
    pattern = r"(?:[A-Za-z_][A-Za-z0-9_]*/)+[A-Za-z0-9_-][A-Za-z0-9_.-]*"
    if name != "Build.vt" and not re.fullmatch(pattern, name):
        raise ValueError("invalid source key", name)
    path = root
    for part in name.split("/"):
        if part == "_" or part.endswith(".") or (sys.platform == "win32" and
                part.split(".")[0].upper() in DEVICES):
            raise ValueError("invalid component", part)
        path /= part
        info = path.lstat()
        attrs = getattr(info, "st_file_attributes", 0)
        if stat.S_ISLNK(info.st_mode) or attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("linked source", path)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("expected regular file", path)
    return path.read_bytes()


DEVICES = {"CON", "PRN", "AUX", "NUL"} | {p + str(i) for p in ("COM", "LPT") for i in range(10)}


def execute(program, data):
    return subprocess.run([str(program.resolve())], input=data, stdout=subprocess.PIPE,
                          check=True, timeout=900).stdout


def save(path, image):
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        staged.write_bytes(image)
        staged.chmod(0o755)
        staged.replace(path)
    return path


def generate(body):
    data = bytearray()
    while True:
        chunk, sep, body = body.partition(b"\0")
        data.extend(chunk)
        if not sep or not body or body[0] > 1:
            raise ValueError("invalid generator input")
        escape, body = body[0], body[1:]
        if not escape:
            break
        data.append(0)
    with TemporaryDirectory() as tmp:
        return execute(save(Path(tmp) / ("generator" + SUFFIX), body), data)


def project(compiler, goal, root=ROOT, *, generators=False, log=None):
    request = bytearray(b"\x01" + record(goal.encode("ascii")) + record(source(root, b"Build.vt")))
    seen = set()
    batches = []
    while True:
        try:
            reply = execute(compiler, request)
        except subprocess.CalledProcessError as error:
            error.packet = bytes(request)
            raise
        mode, body = reply[:1], reply[1:]
        if mode == b"\0" and body:
            return body, bytes(request), batches
        if mode == b"\2":
            if not generators:
                raise ValueError("generator execution requires explicit opt-in")
            key, sep, body = body.partition(b"\0")
            if not sep or not key.startswith(b"@/"):
                raise ValueError("invalid generator key")
            keys = [key]
        elif mode == b"\1" and body.endswith(b"\0"):
            keys = body[:-1].split(b"\0")
        else:
            raise ValueError("invalid response", reply[:32])
        batches.append(len(keys))
        for key in keys:
            if not key or key in seen:
                raise ValueError("empty or repeated request", key)
            seen.add(key)
            if log is not None:
                log.append(("read " if mode == b"\1" else "run ") + key.decode("ascii"))
            value = source(root, key) if mode == b"\1" else generate(body)
            request.extend(record(key) + record(value))


def hosted(target):
    return COMPILER if target == HOST else OUT / ("to-" + target + SUFFIX)


def build(target=HOST):
    """Build only the requested compiler, without running the result."""
    image, _, _ = project(SEED, target)
    return save(hosted(target), image)


def selfhost():
    """Stop at the first compiler that rebuilds itself on the same input."""
    current = SEED.read_bytes()
    driver = SEED
    transcript = None
    seen = {sha256(current).digest(): 0}
    deadline = monotonic() + 900
    with TemporaryDirectory() as tmp:
        while True:
            if monotonic() >= deadline:
                raise TimeoutError("bootstrap has not reached a fixed point")
            image, packet, batches = project(driver, HOST)
            if transcript is None:
                transcript = packet
            elif packet != transcript:
                raise ValueError("bootstrap input changed", len(seen))

            step = len(seen)
            digest = sha256(image).digest()
            print(f"{HOST} G{step} {batches} {len(image)} B {digest.hex()}", flush=True)
            if image == current:
                save(COMPILER, image)
                print(f"PASS fixed point G{step - 1} = G{step}")
                return packet
            if digest in seen:
                raise ValueError(f"bootstrap cycle G{seen[digest]} -> G{step}")
            seen[digest] = step
            current = image
            driver = save(Path(tmp) / COMPILER.name, current)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="rebuild until the compiler reproduces itself")
    parser.add_argument("--target", choices=GOALS, default=HOST, help="output architecture of the compiler")
    parser.add_argument("--goal", help="also build this project with the resulting compiler")
    parser.add_argument("--generators", action="store_true", help="allow trusted native project generators")
    args = parser.parse_args()
    target = args.target
    if args.goal is not None and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", args.goal):
        parser.error("invalid goal")
    if args.generators and target != HOST:
        parser.error("generators must run on the local platform")
    if args.verify:
        selfhost()
        print(COMPILER)
        if target != HOST:
            print(save(hosted(target), project(COMPILER, target)[0]))
    else:
        print(build(target))
    if args.goal:
        image = project(hosted(target), args.goal, generators=args.generators)[0]
        suffix = {WINDOWS: ".exe", LINUX: "", RV: ".elf"}[target]
        print(save(OUT / target / (args.goal + suffix), image))


if __name__ == "__main__":
    main()

"""Native Verto bootstrap and project transport for trusted source trees."""
import argparse
from hashlib import sha256
from os import fsdecode, fsencode
from pathlib import Path
import platform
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


DEVICES = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    p + i for p in ("COM", "LPT") for i in "0123456789¹²³"
}


def component(name):
    """Require one filesystem component. Verto checks project spelling."""
    if name in ("", ".", "..") or "/" in name or "\0" in name:
        raise ValueError("invalid path component", name)
    if HOST == WINDOWS and (name.endswith((" ", ".")) or
                            any(c in '\\:<>"|?*' or ord(c) < 32 for c in name) or
                            name.partition(".")[0].rstrip(" ").upper() in DEVICES):
        raise ValueError("invalid Windows path component", name)
    return name


def source(root, key):
    path = root
    for part in fsdecode(key).split("/"):
        path /= component(part)
        info = path.lstat()
        attrs = getattr(info, "st_file_attributes", 0)
        if stat.S_ISLNK(info.st_mode) or attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("linked source", path)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("expected regular file", path)
    return path.read_bytes()


def remaining(deadline):
    if deadline is None:
        return 900
    seconds = deadline - monotonic()
    if seconds <= 0:
        raise TimeoutError("bootstrap time budget exhausted")
    return seconds


def execute(program, data, *, deadline=None):
    return subprocess.run([str(program.resolve())], input=data, stdout=subprocess.PIPE,
                          check=True, timeout=remaining(deadline)).stdout


def save(path, image, *, deadline=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        staged.write_bytes(image)
        staged.chmod(0o755)
        remaining(deadline)
        staged.replace(path)
    return path


def generate(body, *, deadline=None):
    data = bytearray()
    start = 0
    while True:
        end = body.find(b"\0", start)
        if end < 0 or end + 1 >= len(body) or body[end + 1] > 1:
            raise ValueError("invalid generator input")
        data.extend(body[start:end])
        start = end + 2
        if not body[end + 1]:
            break
        data.append(0)
    if start == len(body):
        raise ValueError("missing generator image")
    with TemporaryDirectory() as tmp:
        program = save(Path(tmp) / ("generator" + SUFFIX), body[start:], deadline=deadline)
        return execute(program, data, deadline=deadline)


def project(compiler, goal, root=ROOT, *, generators=False, log=None, deadline=None):
    request = bytearray(b"\x01" + record(fsencode(goal)) + record(source(root, b"Build.vt")))
    seen = set()
    batches = []
    while True:
        try:
            reply = execute(compiler, request, deadline=deadline)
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
            remaining(deadline)
            if not key or key in seen:
                raise ValueError("empty or repeated request", key)
            seen.add(key)
            if log is not None:
                log.append(("read " if mode == b"\1" else "run ") + fsdecode(key))
            value = source(root, key) if mode == b"\1" else generate(body, deadline=deadline)
            request.extend(record(key) + record(value))


def hosted(target):
    return COMPILER if target == HOST else OUT / ("to-" + target + SUFFIX)


def build(target=HOST):
    """Build only the requested compiler, without running the result."""
    image, _, _ = project(SEED, target)
    return save(hosted(target), image)


def selfhost():
    """Stop at the first compiler that rebuilds itself on the same input."""
    deadline = monotonic() + 900
    current = SEED.read_bytes()
    driver = SEED
    transcript = None
    seen = {sha256(current).digest(): 0}
    with TemporaryDirectory() as tmp:
        while True:
            remaining(deadline)
            image, packet, batches = project(driver, HOST, deadline=deadline)
            remaining(deadline)
            if transcript is None:
                transcript = packet
            elif packet != transcript:
                raise ValueError("bootstrap input changed", len(seen))

            step = len(seen)
            digest = sha256(image).digest()
            print(f"{HOST} G{step} {batches} {len(image)} B {digest.hex()}", flush=True)
            if image == current:
                save(COMPILER, image, deadline=deadline)
                print(f"PASS fixed point G{step - 1} = G{step}")
                return packet
            if digest in seen:
                raise ValueError(f"bootstrap cycle G{seen[digest]} -> G{step}")
            seen[digest] = step
            current = image
            driver = save(Path(tmp) / COMPILER.name, current, deadline=deadline)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="rebuild until the compiler reproduces itself")
    parser.add_argument("--target", choices=GOALS, default=HOST, help="output architecture of the compiler")
    parser.add_argument("--goal", help="also build this project with the resulting compiler")
    parser.add_argument("--generators", action="store_true", help="allow trusted native project generators")
    args = parser.parse_args()
    target = args.target
    if args.generators and target != HOST:
        parser.error("generators must run on the local platform")
    if args.verify:
        selfhost()
        print(COMPILER)
        if target != HOST:
            print(save(hosted(target), project(COMPILER, target)[0]))
    else:
        print(build(target))
    if args.goal is not None:
        image = project(hosted(target), args.goal, generators=args.generators)[0]
        suffix = {WINDOWS: ".exe", LINUX: "", RV: ".elf"}[target]
        print(save(OUT / target / component(args.goal + suffix), image))


if __name__ == "__main__":
    main()

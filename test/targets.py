"""Build the nine compilers from project requests and compare all 27 results."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from itertools import product
import os
from pathlib import Path
import subprocess
import time

from x64 import elf, pe

BUILD = Path("build")
OUTPUT = BUILD / "matrix"
RV, LINUX, WINDOWS = "Verto", "LinuxX64", "WindowsX64"
HOSTS = (WINDOWS, RV, LINUX)
FIRST = {RV: BUILD / "Verto.elf", LINUX: BUILD / "verto", WINDOWS: BUILD / "Verto.exe"}


def execute(host, path, data):
    if host == WINDOWS:
        if "WINE" not in os.environ:
            from x64.windows import WindowsFixture
            return WindowsFixture(path.read_bytes(), data).run()
        cmd = [os.environ["WINE"], path]
    elif host == RV:
        cmd = [BUILD / "run", path]
    else:
        cmd = [path]
    p = subprocess.run(cmd, input=data, capture_output=True, timeout=900)
    if p.returncode < 0 or (host == RV and p.returncode > 1):
        raise RuntimeError(path, p.returncode, p.stderr[:256])
    return p.returncode, p.stdout


def compile_project(host, compiler, goal):
    packet = (BUILD / (goal + ".in")).read_bytes()
    status, reply = execute(host, compiler, packet)
    if status or not reply.startswith(b"\0"):
        raise ValueError(host, compiler, goal, status, reply[:32])
    return reply[1:]


def binary(host, target):
    return OUTPUT / (host + "-to-" + target + (".exe" if host == WINDOWS else ""))


def build(host, target):
    # The first generation is built by the RV seed and the two cross
    # compilers. Each native compiler now builds its entire row, including G2.
    data = compile_project(host, FIRST[host], target)
    if host == WINDOWS:
        pe.inspect(data)
    elif host == LINUX:
        elf.inspect(data)
    if host == RV and data != (BUILD / (target + ".elf")).read_bytes():
        raise ValueError("cross compiler differs", target)
    if host == target and data != FIRST[host].read_bytes():
        raise ValueError("G2 differs", host)
    path = binary(host, target)
    path.write_bytes(data)
    path.chmod(0o755)
    return f"{path.name} {len(data)} bytes {sha256(data).hexdigest()}"


def compare(host, target, goal):
    # host -> target compiling goal must yield target -> goal.
    image = compile_project(host, binary(host, target), goal)
    if image != binary(target, goal).read_bytes():
        raise ValueError("host-dependent output", host, target, goal)
    return f"{host} -> {target} built {goal}"


def batch(pool, task, args):
    jobs = [pool.submit(task, *item) for item in args]
    for job in as_completed(jobs):
        print("PASS", job.result(), flush=True)


def main():
    OUTPUT.mkdir(exist_ok=True)
    started = time.monotonic()
    print("PE runner:", os.environ.get("WINE", "Unicorn / Win64 fixture"), flush=True)
    with ProcessPoolExecutor(max_workers=int(os.environ.get("JOBS", "3"))) as pool:
        batch(pool, build, product(HOSTS, repeat=2))
        batch(pool, compare, product(HOSTS, repeat=3))
    print("PASS 9 compilers, 27 byte comparisons, three generations per host",
          round(time.monotonic() - started), "seconds", flush=True)


if __name__ == "__main__":
    main()

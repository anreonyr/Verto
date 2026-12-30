"""Drive the actual Verto rules with controlled services and a real backend edit."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import host
from runtime import variant


def transitions(root):
    source = (Path("Compiler/Driver/Build.vt").read_bytes() + b"\n" +
              Path("test/runtime/Driver.vt").read_bytes())
    driver = host.save(root / ("driver" + host.SUFFIX), host.execute(host.SEED, source))
    for inputs, result in ((b"aA", b"AD"), (b"aBCDEE", b"ED"), (b"aBA", b"cycle"),
                           (b"aBCB", b"cycle"), (b"bBB", b"input")):
        assert host.execute(driver, inputs) == result, inputs
    print("PASS Verto driver convergence, cycles, input drift and publication")


def generator_frames(root):
    driver = root / ("driver" + host.SUFFIX)
    payload = bytes(65536) + bytes(range(256))
    image = bytes(range(256)) * 512
    request = b"X" + payload.replace(b"\0", b"\0\1") + b"\0\0" + image
    assert host.execute(driver, request) == b"X" + host.record(payload) + image
    for bad in (b"text", b"x\0", b"\0\2", b"\0\1", b"\0\0"):
        p = subprocess.run([driver], input=b"X" + bad, capture_output=True)
        assert (p.returncode == 1 and not p.stdout) or p.stdout == b"Eescape"
    print("PASS Verto generator framing, escapes and truncated input")


def changed_backend(root):
    variant.prepare(root)
    variant.replace(root / "Compiler/Target/ISA/X64/Stream/Control.vt",
                    "[?Go : key] => [NearJump [key]]", "[?Go : key] => [MoveQ [R13, R13], NearJump [key]]")
    (root / "tool").mkdir()
    seed = Path(shutil.copy(host.SEED, root / "tool"))
    output = root / host.COMPILER.relative_to(host.ROOT)

    def run(*args, **kwargs):
        return subprocess.run([*host.command(root), *args], cwd=root, timeout=930, **kwargs)

    with (root / "Build.vt").open("ab") as script:
        script.write(b'\nBuild-Fast ~ => ["A","Run",[["A","my-lib",[["_"],~,~,"Run"],~]]]\n')
        script.write(b'Copy ~ => ["B","Main",[["B","my-lib",[["Copy.vt"],~,~,"Main"],~]]]\n')
        script.write(b'Gen ~ => ["A","Run",[["A","my-lib",[[[~,"Copy","slot",["_"]]],~,~,"Run"],~]]]\n')
    (root / "my-lib").mkdir()
    (root / "my-lib/_").write_bytes(b"Run x => x\n;; \0\xff\n")
    (root / "my-lib/Copy.vt").write_bytes(b"Main x => x\n")
    run("--goal", "Build-Fast", check=True)
    program = output.parent / host.HOST / ("Build-Fast" + host.SUFFIX)
    assert host.execute(program, b"test") == b"test"
    daily = output.read_bytes()
    assert daily != seed.read_bytes()
    denied = run("--goal", "Gen", capture_output=True)
    assert denied.returncode and b"generator" in denied.stderr, denied
    run("--verify", "--generators", "--goal", "Gen", check=True)
    generated = program.with_name("Gen" + host.SUFFIX)
    assert host.execute(generated, b"test") == b"test"
    stable = output.read_bytes()
    assert stable != daily and stable != seed.read_bytes()

    shutil.copytree("test", root / "test")
    env = os.environ.copy()
    env.pop("GITHUB_OUTPUT", None)
    subprocess.run([sys.executable, "-Bu", "test/verify.py", "matrix"],
                   cwd=root, env=env, check=True, timeout=1800)
    assert output.read_bytes() == stable
    print("PASS standalone matrix retains the changed backend's fixed point")
    result = run("--reproduce", capture_output=True)
    assert result.returncode and b"seed" in result.stderr, result
    assert seed.read_bytes() == host.SEED.read_bytes() and output.read_bytes() == stable
    print("PASS changed backend converges independently of seed reproduction")


def main():
    with TemporaryDirectory() as tmp:
        transitions(Path(tmp))
        generator_frames(Path(tmp))
        changed_backend(Path(tmp))

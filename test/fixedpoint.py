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
    driver = host.save(root / ("driver" + host.SUFFIX),
                       host.execute(host.SEED, Path("tool/Build.vt").read_bytes()))

    def check(images, failure=None, drift=False):
        slots = {b"0": b"A"}
        data = b"+LinuxX64\0--verify\0"
        calls, published = [], []
        for _ in range(300):
            reply = host.execute(driver, data)
            op, a, b, count, body = reply.split(b"\0", 4)
            data, payload = body[:int(count)], body[int(count):]
            if op == b"R":
                assert a == b"Build.vt"
                data += b"changed" if drift and calls else b"input"
            elif op == b"W":
                slots[a] = payload
            elif op == b"X":
                calls.append(slots[a])
                index = len(calls) - 1
                assert calls[-1] == (b"A" if not index else images[index - 1])
                assert slots[b].startswith(b"\1" + host.record(b"LinuxX64"))
                data += b"\0" + images[index]
            elif op == b"C":
                data += bytes([slots[a] == slots[b]])
            elif op == b"L":
                assert a.startswith(b"G")
            elif op == b"P":
                assert b == b"verto"
                published.append(slots[a])
            else:
                assert (op, a) == ((b"E", failure) if failure else (b"D", b""))
                break
        else:
            raise AssertionError("driver did not stop")
        assert len(calls) == len(images)
        assert published == ([] if failure else [images[-1]])
        assert slots[b"0"] == b"A"

    check([b"A"])
    check([b"B", b"C", b"D", b"E", b"E"])
    check([b"B", b"A"], b"cycle")
    check([b"B", b"C", b"B"], b"cycle")
    check([b"B", b"B"], b"input", drift=True)
    print("PASS Verto driver convergence, cycles, input drift and publication")


def generator_frames(root):
    driver = root / ("driver" + host.SUFFIX)

    def step(data):
        op, a, b, count, body = host.execute(driver, data).split(b"\0", 4)
        return op, a, b, body[:int(count)], body[int(count):]

    # Reach a user goal through normal services, without knowledge of the
    # continuation representation. Exercise binary input and output separately.
    op, a, b, state, _ = step(b"+LinuxX64\0--goal\0Run\0--generators\0")
    for expected, response in ((b"R", b"root"), (b"W", b""), (b"X", b"\0compiler"),
                               (b"W", b""), (b"P", b""), (b"R", b"root"), (b"W", b"")):
        assert op == expected
        op, a, b, state, _ = step(state + response)
    assert op == b"X"
    payload = bytes(65536) + bytes(range(256))
    image = bytes(range(256)) * 512
    key = b"@/Run/A/slot"
    request = state + b"\2" + key + b"\0"
    op, data, _, state, body = step(request + payload.replace(b"\0", b"\0\1") + b"\0\0" + image)
    assert op == b"W" and body == payload
    op, program, _, state, body = step(state)
    assert op == b"W" and body == image
    op, a, b, state, _ = step(state)
    assert (op, a, b) == (b"X", program, data)
    op, _, _, state, body = step(state + payload)
    assert op == b"A" and body == host.record(key) + host.record(payload)
    for bad in (b"text", b"x\0", b"\0\2", b"\0\1", b"\0\0"):
        p = subprocess.run([driver], input=request + bad, capture_output=True)
        assert (p.returncode == 1 and not p.stdout) or p.stdout.startswith(b"E\0")
    print("PASS Verto generator framing, escapes and truncated input")


def changed_backend(root):
    variant.prepare(root)
    variant.replace(root / "Compiler/Target/ISA/X64/Stream/Control.vt",
                    "MoveQ [R13, Rbx], ProgramOffset", "MoveQ [R13, Rbx], MoveQ [R13, Rbx], ProgramOffset")
    (root / "tool").mkdir()
    for name in ("Build.vt", "build", "build.ps1"):
        shutil.copy(Path("tool") / name, root / "tool")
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

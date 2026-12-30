"""Check bootstrap boundaries with controlled transitions and a real backend edit."""
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from runtime import variant
from tool import bootstrap


def transitions(root):
    seed, output = root / "seed", root / "output"
    seed.write_bytes(b"A")

    def check(images, failure=None, drift=False):
        output.write_bytes(b"prior")
        calls = []

        def compile_one(driver, goal, *, deadline):
            assert goal == bootstrap.HOST
            calls.append(driver.read_bytes())
            index = len(calls) - 1
            assert calls[-1] == (b"A" if not index else images[index - 1])
            return images[index], b"changed" if drift and index else b"input", []

        with patch.multiple(bootstrap, SEED=seed, COMPILER=output, project=compile_one):
            with redirect_stdout(StringIO()):
                try:
                    assert bootstrap.selfhost() == b"input"
                except ValueError as error:
                    assert failure and failure in str(error), error
                else:
                    assert not failure
        assert len(calls) == len(images)
        assert output.read_bytes() == (b"prior" if failure else images[-1])
        assert seed.read_bytes() == b"A"

    check([b"A"])
    check([b"B", b"C", b"D", b"E", b"E"])
    check([b"B", b"A"], "cycle")
    check([b"B", b"C", b"B"], "cycle")
    check([b"B", b"B"], "input changed", drift=True)
    print("PASS immediate and delayed convergence, cycles, input drift and atomic publication")


def time_budget(root):
    seed, output = root / "seed", root / "output"
    seed.write_bytes(b"A")
    output.write_bytes(b"prior")
    elapsed = 0
    limits = []

    def process(args, *, timeout, **kwargs):
        nonlocal elapsed
        limits.append(timeout)
        if len(limits) == 1:
            elapsed = 400
            reply = b"\1Compiler/Main.vt\0"
        else:
            # Even a matching result must be discarded if it arrived late.
            elapsed = 901
            reply = b"\0A"
        return subprocess.CompletedProcess(args, 0, stdout=reply)

    with patch.multiple(bootstrap, SEED=seed, COMPILER=output, monotonic=lambda: elapsed):
        with patch.object(subprocess, "run", process):
            try:
                bootstrap.selfhost()
            except TimeoutError:
                pass
            else:
                raise AssertionError("late fixed point published")
    assert limits == [900, 500] and output.read_bytes() == b"prior"
    print("PASS successive requests share one deadline and reject late convergence")


def changed_backend(root):
    # A redundant move changes the compiler first, then the code it emits.
    variant.prepare(root)
    variant.replace(root / "Compiler/Target/ISA/X64/Stream/Control.vt",
                    "MoveQ [R13, Rbx], ProgramOffset", "MoveQ [R13, Rbx], MoveQ [R13, Rbx], ProgramOffset")
    (root / "tool").mkdir()
    shutil.copy("tool/bootstrap.py", root / "tool")
    seed = Path(shutil.copy(bootstrap.SEED, root / "tool"))
    output = root / bootstrap.COMPILER.relative_to(bootstrap.ROOT)

    def run(*args, **kwargs):
        return subprocess.run([sys.executable, "-Bu", *args], cwd=root, timeout=900, **kwargs)

    with (root / "Build.vt").open("ab") as script:
        script.write(b'\nBuild-Fast ~ => ["A","Run",[["A","my-lib",[["_"],~,~,"Run"],~]]]\n')
    (root / "my-lib").mkdir()
    (root / "my-lib/_").write_bytes(b"Run x => x\n")
    run("tool/bootstrap.py", "--goal", "Build-Fast", check=True)
    program = output.parent / bootstrap.HOST / ("Build-Fast" + bootstrap.SUFFIX)
    assert bootstrap.execute(program, b"test") == b"test"
    daily = output.read_bytes()
    assert daily != seed.read_bytes()
    run("tool/bootstrap.py", "--verify", check=True)
    stable = output.read_bytes()
    assert stable != daily and stable != seed.read_bytes()

    shutil.copytree("test", root / "test")
    # The variant must not publish its matrix as the normal CI result.
    env = os.environ.copy()
    env.pop("GITHUB_OUTPUT", None)
    run("test/verify.py", "matrix", check=True, env=env)
    assert output.read_bytes() == stable
    print("PASS standalone matrix retains the changed backend's fixed point")
    result = run("test/verify.py", "reproduce", capture_output=True)
    assert result.returncode == 1 and b"differs from the checked-in seed" in result.stderr, result
    assert seed.read_bytes() == bootstrap.SEED.read_bytes() and output.read_bytes() == stable
    print("PASS changed backend converges independently of seed reproduction")


def main():
    with TemporaryDirectory() as tmp:
        transitions(Path(tmp))
        time_budget(Path(tmp))
        changed_backend(Path(tmp))

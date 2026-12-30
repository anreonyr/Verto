"""Check all backends, then run native packets and their traced counterparts."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from machine import packet, snapshots, states
from native import run
from runtime.variant import TRACER
from targets import inspect, riscv
from tool.bootstrap import GOALS, HOST, RV, hosted, execute


def main():
    images = sha256()
    with TemporaryDirectory() as tmp:
        programs = packet.Programs(Path(tmp))

        def compile_source(source, error=None):
            for target in GOALS:
                compiler = hosted(target)
                result = run(compiler, source)
                if error:
                    assert (result.returncode, result.stdout) == (1, b""), (target, source)
                    diagnostic = execute(compiler, b"\x02" + source)
                    assert diagnostic.startswith(error.encode() + b" "), (target, error, diagnostic)
                    images.update(sha256(diagnostic).digest())
                    continue
                assert result.returncode == 0, (target, source)
                image = result.stdout
                inspect[target](image)
                images.update(sha256(image).digest())
                if target == HOST:
                    native = image
                if target == RV:
                    start = riscv(image)
                    # State code has no embedded stream data, only RV64I words.
                    assert all(image[i] & 3 == 3 for i in range(start, len(image), 4))
            if error:
                return b""
            return programs.install(native, execute(TRACER, source))

        snapshots.verify(compile_source, programs.execute)
        states.verify(compile_source, programs.execute)
        normal, _ = next(iter(programs.images.values()))
        for invalid in (bytes(4351), bytes(4353), bytes(4352), b"\1" + bytes(4351)):
            p = run(normal, invalid)
            assert (p.returncode, p.stdout) == (1, b"")
    print("PASS machine images, diagnostics and full packets", images.hexdigest(), packet.digest.hexdigest())
    return images.hexdigest() + packet.digest.hexdigest()

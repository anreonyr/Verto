"""Compile and run the examples directly on this host."""
from pathlib import Path
from tempfile import TemporaryDirectory

from native import SUFFIX, run, save
from tool.bootstrap import COMPILER, project


def main():
    with TemporaryDirectory() as tmp:
        payload = bytes(range(256)) * 3 + b"otreV"
        for goal, cases in [
            ("Reverse", [(b"", b""), (bytes(range(256)), bytes(reversed(range(256)))),
                         (payload, payload[::-1])]),
            ("Position", [(b"AAB", b"BA"), (b"ACB", None)]),
        ]:
            image, packet, _ = project(COMPILER, goal)
            assert ("Examples/" + goal + "/Main.vt").encode() in packet
            path = save(Path(tmp) / (goal + SUFFIX), image)
            for data, expected in cases:
                p = run(path, data)
                assert (p.returncode, p.stdout) == (int(expected is None), expected or b"")
    print("PASS native examples")

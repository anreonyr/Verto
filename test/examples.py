"""Compile and run the examples directly on this host."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from native import SUFFIX, run, save
from host import COMPILER, ROOT, project


def check(path, cases):
    for data, expected in cases:
        p = run(path, data)
        assert (p.returncode, p.stdout) == (int(expected is None), expected or b""), (path, data)


def guide(tmp):
    # Keep the first line of each standalone file, including an empty name list.
    text = (ROOT / "document/Language.md").read_text(encoding="utf-8")
    sources = re.findall(r"^```verto\n(.*?)^```$", text, re.MULTILINE | re.DOTALL)
    cases = [
        [(b"abcd", b"dcba")],
        [(b"K", b"K")],
        [(b"x", b"A"), (b"y", b"A"), (b"z", b"B"), (b"q", b"C"), (b"xy", b"")],
        [(b"S", b"A"), (b"F", None)],
        [(b"AB", b"ABY")],
        [(b"AB", b"BD")],
    ]
    assert len(sources) == len(cases), "Each guide program needs an execution case"
    for index, (source, inputs) in enumerate(zip(sources, cases), 1):
        compiled = run(COMPILER, source.encode("ascii"))
        assert compiled.returncode == 0, (index, compiled.stderr)
        path = save(tmp / ("guide-" + str(index) + SUFFIX), compiled.stdout)
        check(path, inputs)
    print("PASS language guide", len(sources), "programs")


def main():
    with TemporaryDirectory() as tmp:
        guide(Path(tmp))
        payload = bytes(range(256)) * 3 + b"otreV"
        for goal, cases in [
            ("Reverse", [(b"", b""), (bytes(range(256)), bytes(reversed(range(256)))),
                         (payload, payload[::-1])]),
            ("Position", [(b"AAB", b"BA"), (b"ACB", None)]),
        ]:
            image, packet, _ = project(COMPILER, goal)
            assert ("Examples/" + goal + "/Main.vt").encode() in packet
            path = save(Path(tmp) / (goal + SUFFIX), image)
            check(path, cases)
    print("PASS native examples")

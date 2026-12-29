"""Compare observable stream behavior against the shared language fixtures and r6."""
import json
import random
import runpy
import sys
from unittest.mock import patch

from differential import R5, R6, check
from trees import encode, leaves, name_input, trials


def project(*records):
    return b"\0" + b"".join(str(len(item)).encode() + b":" + item + b"," for item in records)


def old_syntax(text):
    header, sep, body = text.encode("latin1").partition(b"\n")
    return header + sep + b"//%v1\n" + body if sep else header


def stream_suites(test):
    rng = random.Random(test.args.seed)
    full = test.args.full
    examples = R5 / "examples"
    programs = R5 / "targets"
    local = test.target.root / "examples"
    test.stream("swap", (local / "SwapBytes.vt").read_bytes(),
                [(b"AB", b"BA"), (b"\xff\0", b"\0\xff"), (b"A", None), (b"", None), (b"abc", None)])
    test.stream("pair-check", (local / "CheckPair.vt").read_bytes(),
                [(b"ABAB", b"OK"), (b"ABBA", None), (b"\0\xff\0\xff", b"OK"), (b"ABC", None)])
    lengths = [0, 1, 7, 127, 128, 129, 255, 256, 257, 4096, 65537]
    if full:
        lengths += [131071, 1048576]
    inputs = [b"\r\n\0\x1a\xff", bytes(range(256))] + [rng.randbytes(n) for n in lengths]
    test.stream("identity", (local / "Identity.vt").read_bytes(), [(x, x) for x in inputs], pipes=True)
    test.stream("late-error", b"\nMain input => Copy input\nCopy [x : rest] => [x : Copy rest]\n"
                b"Copy ~ => [300]\n", [(b"Y" * 513, None)])
    test.stream("lazy-tail", b"\nMain _ => [65, 66 : Fault ~]\nFault [x] => x\n", [(b"", None)])
    test.stream("free-list", (R6 / "tests/runtime/FreeList.vt").read_bytes(),
                [(b"AB", b"AAB"), (b"\xff\0", b"\xff\xff\0"), (b"", b"E")])
    test.stream("copy", (programs / "Copy.vt").read_bytes(), [(b"ab", b"Ab"), (b"\0\xff", b"A\xff")])
    src = project(b'\nMain ~ => [["App","Main"],[["App",["A","B"],~,~,"Main"]]]\n',
                  b"A", b"Main x => Apply x ;; trailing comment", b"B", b"Apply [a,b] => [b,a]\n")
    test.stream("two-files", src, [(b"AB", b"BA"), (b"A", None)])
    test.reject_stream("truncated-project", src[:-1])
    test.reject_stream("duplicate-key", src + b"1:A,1:B,")
    test.diagnostic(b"\2" + src, b"OK")
    test.diagnostic(b"\2" + (local / "SwapRegisters.vt").read_bytes(), b"OK")

    def positions():
        for t in [b"abc", b"xxx", b"\0\xff\0", b"\xff\0\xff"] + [rng.randbytes(3) for _ in range(60 if full else 4)]:
            a, b, c = t
            yield b"T" + t, t * 2 + bytes([b, a, b]) + b"NYY" + bytes([c])
        yield b"F", None

    def tree_inputs():
        for a, b, c, d in trials(rng, 1024 if full else 12):
            flags = [a == b, c == d, (a, c) == (b, d), leaves(a) == leaves(b), leaves(c) == leaves(d), True]
            yield (b"".join(map(encode, (a, b, c, d))),
                   bytes(89 if flag else 78 for flag in flags) + b"".join(map(encode, (a, c, a, d, b, c))))

    test.stream("positions", (programs / "Positions.vt").read_bytes(), positions())
    test.stream("trees", (examples / "CheckTrees.vt").read_bytes(), tree_inputs())
    test.stream("530-names", name_input(530), [(b"\0", b"N"), (b"\1", b"N"), (b"\2", b"Y")])
    cases = json.loads((programs / "cases.json").read_bytes())
    if full:
        cases += json.loads((programs / "small.json").read_bytes())
        check(len(cases) == 1060, "maze fixture count")
    test.stream("maze", (programs / "Maze.vt").read_bytes(),
                [(c["input"].encode(), c["expected"].encode()) for c in cases])
    print("PASS byte streams, errors, projects, positions, trees, 530 names and", len(cases), "mazes", flush=True)
    frontend(test)
    if full:
        historical(test)


def frontend(test):
    # Read the original fixture dictionaries without invoking their ELF-only main.
    fixture = R5 / "tests/frontend.py"
    with patch.object(sys, "argv", [str(fixture), str(test.args.guest), str(test.args.compiler)]):
        corpus = runpy.run_path(str(fixture))
    for name, (source, inputs) in corpus["positive"].items():
        test.stream(name, source, inputs.items())
    for name, (source, control, _) in corpus["negative"].items():
        check(control in corpus["positive"], "missing control", control)
        test.reject_stream(name, source)
    escape = {10: b"n", 9: b"t", 13: b"r", 0: b"0", 39: b"'", 92: b"\\", 34: b'"'}

    def literal(n):
        return b"'" + (b"\\" + escape[n] if n in escape else bytes([n])) + b"'"

    def source(items):
        return b"\n;; characters\r\nMain _ => [" + b", ".join(items) + b'] ;; "//\r\n'

    for first in range(0, 128, 12):
        values = bytes(range(first, min(first + 12, 128)))
        char = test.stream("characters", source(map(literal, values)), [(b"", values)])
        number = test.stream("decimal", source(str(i).encode() for i in values), [(b"", values)])
        check(char == number, "character/decimal image", first)
    for bad in [b"''", b"'ab'", b"'\\q'", b"'\\'", b"'\n'", b"'a", b"'\xc3\xa9'"]:
        test.reject_stream("bad-character", source([bad]))
    print("PASS v2 frontend corpus, all ASCII literals and invalid controls", flush=True)


def historical(test):
    base = R5 / "work/tests"

    def rows(name):
        return json.loads((base / (name + ".json")).read_bytes())

    for path in sorted(base.glob("*.vt")):
        runs = [(arg.encode("latin1"), None if want is None else want.encode("latin1"))
                for arg, want in rows(path.stem)]
        test.stream(path.name, old_syntax(path.read_text(encoding="utf-8")), runs)
    for name, source in rows("Reject").items():
        test.reject_stream(name, old_syntax(source))
    for kind in ["Lines", "Declarations"]:
        for row in rows(kind):
            name, source = row[:2]
            want = row[2] if len(row) == 3 else None
            if isinstance(want, str):
                test.stream(name, old_syntax(source), [(b"X" if kind == "Lines" else b"", want.encode("latin1"))])
            else:
                test.reject_stream(name, old_syntax(source))
    for row in rows("Check"):
        want = None if row["rc"] else row["expected"].encode("latin1")
        test.stream(row["name"], old_syntax(row["source"] + "\n"), [(b"", want)])
    print("PASS historical v1 sources explicitly selected by //%v1", flush=True)

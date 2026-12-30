"""Check packet alignment, address observation and field diagnostics."""
from itertools import product
import json
import os
from pathlib import Path
import shlex
import struct
import subprocess
import tempfile

from project import packet, unit
from runtime import variant


COMPILER = Path("build/Verto.elf")


def rules(file, first=None, stop=None):
    """Select actual top-level rules without pulling in the assembler."""
    text = Path(file + ".vt").read_text()
    start = text.index("\n" + first) if first else 0
    end = text.index("\n" + stop, start + 1) if stop else len(text)
    return text[start:end] + "\n"


def source():
    return "".join([
        "Yes No Deeper Less Same Label Jal Beq Bne Bltu Extent Entry Pointer Data Store "
        "WriteJump GetCode GetSymbol Literal TestWord PairFrom Recur Reloc Word RelativeEdge "
        "Address WhenNil FarNil WhenNonempty FarNonempty CheckTag WhenPair Inspect FarPair "
        "CheckNil Reject Far Addi Zero\n",
        rules("Sequence/Tree"),
        rules("Compiler/Structure/Name"),
        rules("Compiler/Target/Layout/Atoms"),
        rules("Compiler/Project/Fragment", "CodeRange ", "Text\n"),
        rules("Compiler/Syntax/Token", "Increment\n", "Rank\n"),
        rules("Compiler/Target/Image/Address", stop="Splice "),
        rules("Compiler/Target/Image/Relocation", stop="RelativeWord "),
        rules("Compiler/Target/Image/Relocation", "AlignCode "),
        rules("Compiler/Target/Image/Stream", "FileSize ", "Image "),
        rules("Compiler/Target/Image/Stream", "PlaceCode "),
        rules("Compiler/Target/ISA/RV64I/Packet", "Widen\n"),
        """
;; Select suffixes of Origin without materializing a multi-megabyte image.
AtOffset [a, b, c] => SelectPage [a, b, c, Origin ~]
SelectPage [a, b, c, [lo, mid, hi, reset]]
    => [From [a, lo], From [b, mid], Pages [c, hi], reset]
From
    [a, rest :: [[a : _] : _]] => rest
    [a, [_ : xs]] => From [a, xs]
Pages
    [a, rest :: [[[a, _] : _] : _]] => rest
    [a, [_ : xs]] => Pages [a, xs]
Last ~ => AtOffset [248, 255, 254]
Eight ~ => [1, 2, 3, 4, 5, 6, 7, 8]
Fault [_, [0]] => ~
A ~ => Fault [~, [65]]
B ~ => Fault [~, [66]]
Present [_ : _] => [89]
Tail [_ : xs] => xs
Finish [pc, _, _] => FileSize [pc]
Points [points, _, _] => points
Pack [ops, pc] => PlaceCode [ops, [~ : Addresses pc]]
Size [ops, pc] => FileSize [AdvanceData Points Locate [ops, ., pc, ~, ~]]
Bits
    ~ => ~
    [. : more] => [0 : Bits more]
    [* : more] => [1 : Bits more]
Labels [_, labels, _] => Concat [
    Bits PositionOf [[65], labels],
    Bits PositionOf [[66], labels],
    Bits PositionOf [[67], labels],
    Bits PositionOf [[65], labels]
]
Saved [_, labels, _] => Octets PositionOf [[65], labels]
Octets [bytes, _] => bytes
Edge [_, _, [[?Recur, _, from] : _]] => Bits from
Reuse start => Concat [
    Finish PlaceCode [[Word], start],
    Edge PlaceCode [[Recur [65]], start],
    Finish PlaceCode [[[Literal, [49]]], start]
]
Layout [ops, start] => LayoutCode [PlaceCode [ops, start], ops, start]

;; Preserve word and label ordinals. Distinguish the two padding registers.
Rows
    ~ => ~
    [0, n : rest] => [Label [n] : Rows rest]
    [1, n : rest] => [Word [n] : Rows rest]
Dump
    ~ => ~
    [[?Label, n] : rest] => [0, n : Dump rest]
    [[?Word, n] : rest] => [1, n : Dump rest]
    [[?Addi, 0, 0, 0]] => [2]
    [[?Addi, ?Zero, ?Zero, 0]] => [3]
Main [254 : xs] => Dump AlignCode Rows xs
Main [255 : xs] => Dump AlignStream Rows xs
""",
    ])


def octets(n):
    return n.to_bytes(8, "little")


def word(n):
    return bytes((n >> i) & 1 for i in range(2, 21))


def cases():
    for n in (0, 248, 0xfff8, 0x1ffff8, 0xfdfff8, 0xfefff0):
        lo, mid, hi = octets(n)[:3]
        pc = f"AtOffset [{lo}, {mid}, {hi}]"
        yield f"FileSize [NextPC [{pc}]]", octets(n + 8)
        yield f"Size [[[Data, Eight ~]], {pc}]", octets(n + 8)
        yield f"Size [[Word, Word], {pc}]", octets(n + 8)

    yield ("Labels Locate [[Label [65], Word, Label [66], Word, Label [67]], "
           "., AtOffset [248, 255, 0], ~, ~]"), word(65528) + word(65532) + word(65536) + word(65528)
    yield "Reuse Points Locate [[[Data, Eight ~]], ., AtOffset [248, 255, 0], ~, ~]", (
        octets(65544) + word(65540) + octets(65552))
    ops = "[[Store, 1], Recur [65], [Label, [65]]]"
    for low, end in ((232, 0xffff8), (240, 0x100010)):
        start = f"Points Locate [[[Data, Eight ~]], ., AtOffset [{low}, 255, 15], ~, ~]"
        yield f"Finish Layout [{ops}, {start}]", octets(end)

    # An integer denotes a rejecting observation. The singleton overflow
    # has a Nil tail. A and B inject distinguishable competing failures.
    yield "A ~", 65
    yield "B ~", 66
    yield "Bits WordAt [AtOffset [248, 255, 31], *]", word(0x1ffffc)
    yield "Bits WordAt [AtOffset [0, 0, 32], .]", 0
    yield "Present Locate [[Entry, Entry], ., Last ~, ~, ~]", b"Y"
    yield "Saved Pack [[[Label, [65]], Word], Last ~]", octets(0xfffff8)
    yield "Present Pack [[Word, Recur [65]], Last ~]", b"Y"
    yield "FileSize [NextPC [Last ~]]", 0
    yield "Size [[[Data, Eight ~]], Last ~]", 0
    yield "Size [[Entry : B ~], Last ~]", 66
    yield "Size [[Entry, [Data, A ~]], Last ~]", 65
    yield "Size [[[Data, A ~], [Data, B ~]], Origin ~]", 66
    yield "Size [[[Data, B ~], [Data, A ~]], Origin ~]", 65
    yield "Finish Pack [[Word, Word : B ~], Last ~]", 0
    for op in ("Recur [65]", "[Store, 1], Recur [65]", "[Literal, [49]]", "[Label, [65]]"):
        yield f"Finish Pack [[Word, {op} : B ~], Last ~]", 66
    bad = "Points Locate [[[Data, A ~]], ., Origin ~, ~, ~]"
    yield f"Finish PlaceCode [[Word : B ~], {bad}]", 65
    yield f"Finish PlaceCode [[Recur [65] : B ~], {bad}]", 66
    yield "Dump Tail AlignStream [Word [A ~]]", b"\x03"
    yield "Dump AlignCode [Label [A ~] : B ~]", 65
    yield "Dump Tail AlignCode [Label [A ~] : B ~]", 66
    yield "Dump AlignPackets [[Word [65], Word [66]], ., A ~]", b"\x01A\x01B"
    yield "Dump Tail AlignPackets [[Word [65]], ., A ~]", 65
    yield "Dump Tail AlignPackets [[Word [65] : B ~], ., A ~]", 66


def run(image, data):
    return subprocess.run(["build/run", image], input=data, capture_output=True, timeout=120)


def failure(probe, image, data):
    # Marker bytes alone can alias an internal symbol or heap address.
    normal = run(image, data)
    seen = subprocess.run([probe, image], input=data, capture_output=True, timeout=120)
    assert normal.returncode == seen.returncode == 1 and not normal.stdout and not seen.stdout, data
    path, stats = seen.stderr.splitlines()
    assert stats == normal.stderr.strip(), data
    return json.loads(path)


def layout(work, probe):
    tests = list(cases())
    arms = "".join(f"Main [{i}] => {expr}\n" for i, (expr, _) in enumerate(tests))
    program = run(COMPILER, (source() + arms).encode())
    assert program.returncode == 0 and program.stdout.startswith(b"\x7fELF"), program.stderr
    image = work / "layout.elf"
    image.write_bytes(program.stdout)
    # Target/Image/ELF.vt places Empty and AtomPool at these fixed offsets.
    nil, pool = struct.unpack_from("<QQ", program.stdout, 208)
    for i, (expr, expected) in enumerate(tests):
        data = bytes([i])
        if isinstance(expected, bytes):
            p = run(image, data)
            assert p.returncode == 0 and p.stdout == expected, (expr, p.stdout, p.stderr)
        else:
            path = failure(probe, image, data)
            if expected:
                assert path[-1] == pool + expected * 256, (expr, path)
            else:
                assert path[1:] == [nil, 0, 0, 0], (expr, path)
    for selector, pad in ((254, b"\x02"), (255, b"\x03")):
        for size in range(6):
            for tags in product((0, 1), repeat=size):
                rows = bytes(b for i, tag in enumerate(tags) for b in (tag, 65 + i))
                p = run(image, bytes([selector]) + rows)
                expected = rows + (pad if sum(tags) % 2 else b"")
                assert p.returncode == 0 and p.stdout == expected, (tags, p.stdout, p.stderr)
    print("PASS", len(tests), "layout observations and 126 label/word permutations")


def fields(work, probe):
    # Discovery checks instance paths before reading either source. Two
    # extra candidates defer the same path errors until the ordinary
    # reader inspects a field, independently of how the files were found.
    publication = Path("Compiler/Project/Publication.vt")
    candidates = b"""UnitRows
    [src, ['C']] => UnitRows [src, UnitAddress [['C', '!']]]
    [src, ['A']] => UnitRows [src, UnitAddress [['A', '/', '1']]]
"""
    compiler = variant.compiler(work, publication, candidates + publication.read_bytes())

    def reject(owner, fragment, root="Main x => x\n", reverse=False, image=compiler):
        imports = [("Root", "Main"), (owner, "Aux")]
        if reverse:
            imports.reverse()
        units = [unit("Start", "Main", imports=imports), unit("Root", "Main", root),
                 unit(owner, "Aux", fragment, atoms="Aux")]
        return failure(probe, image, packet(units, "Main", root="Start"))[-1]

    image = compiler.read_bytes()
    heap = struct.unpack_from("<Q", image, 184)[0]
    pool = struct.unpack_from("<Q", image, 216)[0]
    field = "@T [a]\n"
    pear = "Main x => Pear\n"
    assert reject("X", field, pear) == pool + ord("P") * 256
    # Calibrate invalid continuation and invalid initial independently
    # in each image. Internal symbol addresses may differ across builds.
    paths = {"C": "C!", "A": "A/1"}
    early = {name: reject(name, field, image=COMPILER) for name in paths.values()}
    assert len(set(early.values())) == 2
    for name, address in early.items():
        assert reject(name, field + "@T [b]\n", pear, image=COMPILER) == address
    owners = {owner: reject(name, field) for owner, name in paths.items()}
    assert len(set(owners.values())) == 2
    bodies = ("", "Unused _ => Apple\n", "    Foo => Apple\n", "Unused x => x -> Foo\n",
              "Unused x => $\n", "Unused x =>\n", "@U [b,b]\n", "Other _ => !Pear\nSome !Pear => ~\n")
    for owner, address in owners.items():
        assert pool + 65536 <= address < heap and (address - pool) % 256 == 0
        assert reject(owner, field) == address
        assert reject(owner, field + "@T [b]\n") == pool + ord("T") * 256
        assert reject(owner, field + "@U []\n") == 0
        assert reject(owner, "@T [a,a]\n") == address
        for reverse, body, root in product((False, True), bodies, (pear, "Main x => x\n")):
            expected = pool + ord("P") * 256 if not reverse and root == pear else address
            assert reject(owner, field + body, root, reverse) == expected, (owner, body, root, reverse)
    print("PASS 64 field order cases and 15 controls")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions are required")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        probe = work / "probe"
        subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-O2", "-std=gnu11",
                        "-DMARKER_PATH", "tool/Guest.c", "-o", probe], check=True)
        layout(work, probe)
        fields(work, probe)

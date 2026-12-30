"""Check packet alignment, address observation and field diagnostics."""
from itertools import product
from pathlib import Path
import tempfile

from project import packet, unit
from runtime import variant


from native import COMPILER, SUFFIX, MAGIC, failure, run, save
from host import execute, project, HOST


def rules(file, first=None, stop=None):
    """Select actual top-level rules without pulling in the assembler."""
    text = Path(file + ".vt").read_text()
    start = text.index("\n" + first) if first else 0
    end = text.index("\n" + stop, start + 1) if stop else len(text)
    return text[start:end] + "\n"


def source():
    return "".join([
        "Yes No Deeper Less Same Label Jal Beq Bne Bltu Extent Pointer Data Store "
        "WriteJump GetCode GetSymbol Literal TestWord PairFrom Recur Reloc Word RelativeEdge "
        "Address WhenNil FarNil WhenNonempty FarNonempty CheckTag WhenPair Inspect FarPair "
        "CheckNil Reject Far Addi Zero\n",
        rules("Sequence/Tree"),
        rules("Compiler/Structure/Name"),
        rules("Compiler/Target/ISA/X64/Assembly", "EmitInstructions\n", "Rel32 ["),
        rules("Compiler/Target/ISA/X64/Stream/Emission", "PrefixBytes\n"),
        rules("Compiler/Target/Layout/Atoms"),
        rules("Compiler/Project/Fragment", "CodeRange ", "Text\n"),
        rules("Compiler/Syntax/Token", "Increment\n", "Rank\n"),
        rules("Compiler/Target/Image/Address", stop="Splice "),
        rules("Compiler/Target/Image/Address", "TargetWord ", "TargetAddress "),
        rules("Compiler/Target/Image/Relocation", stop="RelativeWord "),
        rules("Compiler/Target/Image/Relocation", "AlignCode "),
        rules("Compiler/Target/Image/Stream", "FileSize ", "Image "),
        rules("Compiler/Structure/Bits", "PairUp", "EncodeFields "),
        rules("Compiler/Target/Image/Stream", "PointerAt ", "ImageWords"),
        rules("Compiler/Target/Image/Stream", "WordPosition "),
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
Pack [ops, pc] => PlaceCode [ops, [~ : Addresses pc], ~]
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
Saved [_, labels, _] => Octets BoundValue [Lookup [[65], labels]]
Octets [bytes, _] => bytes
Edge [_, _, [[?Recur, _, from] : _]] => Bits from
Reuse start => Concat [
    Finish PlaceCode [[Word], start, ~],
    Edge PlaceCode [[Recur [65]], start, ~],
    Finish PlaceCode [[[Literal, [49]]], start, ~]
]
Layout [ops, start] => LayoutCode [ops, start, ~]
Prefix start => Saved LayoutCode [
    [Word, Recur [65]], start,
    Map [With [WordPosition, Alphabet [CodeRange ~]], Insert [[65], [~, WordAt [Origin ~, *]], ~]]
]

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
        # Before and after widening, retain the second word of the first packet.
        yield f"Prefix {start}", octets(0x10004)

    # An integer denotes a rejecting observation. The singleton overflow
    # has a Nil tail. A and B inject distinguishable competing failures.
    # K and L identify keys, A and B identify failing values.
    # Visiting a bucket observes duplicate keys but leaves all values suspended.
    old = "Insert [[75], A ~, ~]"
    bad = f"Insert [[75], B ~, {old}]"
    good = f"Insert [[76], [89], {bad}]"
    collision = f"Insert [[75, 1], [88], {old}]"
    yield f"Present Lookup [[75], IndexLabels {old}]", b"Y"
    yield f"BoundValue [Lookup [[75], IndexLabels {old}]]", 65
    yield f"Present Lookup [[75], IndexLabels {bad}]", 75
    yield f"BoundValue [Lookup [[76], IndexLabels {good}]]", b"Y"
    yield f"BoundValue [Lookup [[75, 1], IndexLabels {collision}]]", b"X"
    yield f"Lookup [[75, 1], IndexLabels {old}]", b""
    yield "Present Lookup [[75], IndexLabels Insert [[75], ~, ~]]", b"Y"
    yield "BoundValue [Lookup [[75], IndexLabels Insert [[75], ~, ~]]]", b""
    yield f"BoundValue [Lookup [[76], IndexLabels {old}]]", 0
    yield f"Present Lookup [[75,1], IndexLabels Insert [[75,1], [88], {bad}]]", 75
    for key, marker in ((75, 65), (76, 66)):
        yield f"BoundValue [Lookup [[{key}], IndexLabels Insert [[75], A ~, Insert [[76], B ~, ~]]]]", marker

    # The runtime observes a complete byte spine. The stream may emit a
    # four-byte prefix without inspecting its suffix or either unused table.
    rows = "[With [CopyBytes, [1, 2, 3, 4 : A ~]] : B ~]"
    yield f"Present EmitInstructions [{rows}, [Append, B ~, B ~], B ~]", 65
    yield f"Present EmitInstructions [{rows}, [PrefixBytes, B ~, B ~], B ~]", b"Y"
    for join in ("Append", "PrefixBytes"):
        kit = f"[{join}, B ~, B ~]"
        yield f"EmitInstructions [[With [CopyBytes, [75]], With [CopyBytes, [76]]], {kit}, [77]]", b"KLM"
        yield f"Present EmitInstructions [[With [CopyBytes, [75]] : B ~], {kit}, A ~]", b"Y"
        yield f"Tail EmitInstructions [[With [CopyBytes, [75]] : B ~], {kit}, A ~]", 66
    yield "A ~", 65
    yield "B ~", 66
    yield "Bits WordAt [AtOffset [248, 255, 31], *]", word(0x1ffffc)
    yield "Bits WordAt [AtOffset [0, 0, 32], .]", 0
    yield "Present Locate [[Extent, Extent], ., Last ~, ~, ~]", b"Y"
    yield "Saved Pack [[[Label, [65]], Word], Last ~]", octets(0xfffff8)
    yield "Present Pack [[Word, Recur [65]], Last ~]", b"Y"
    yield "FileSize [NextPC [Last ~]]", 0
    yield "Size [[[Data, Eight ~]], Last ~]", 0
    yield "Size [[Extent : B ~], Last ~]", 66
    yield "Size [[Extent, [Data, A ~]], Last ~]", 65
    yield "Size [[[Data, A ~], [Data, B ~]], Origin ~]", 66
    yield "Size [[[Data, B ~], [Data, A ~]], Origin ~]", 65
    yield "Finish Pack [[Word, Word : B ~], Last ~]", 0
    for op in ("Recur [65]", "[Store, 1], Recur [65]", "[Literal, [49]]", "[Label, [65]]"):
        yield f"Finish Pack [[Word, {op} : B ~], Last ~]", 66
    bad = "Points Locate [[[Data, A ~]], ., Origin ~, ~, ~]"
    yield f"Finish PlaceCode [[Word : B ~], {bad}, ~]", 65
    yield f"Finish PlaceCode [[Recur [65] : B ~], {bad}, ~]", 66
    yield "Dump Tail AlignStream [Word [A ~]]", b"\x03"
    yield "Dump AlignCode [Label [A ~] : B ~]", 65
    yield "Dump Tail AlignCode [Label [A ~] : B ~]", 66
    yield "Dump AlignPackets [[Word [65], Word [66]], ., A ~]", b"\x01A\x01B"
    yield "Dump Tail AlignPackets [[Word [65]], ., A ~]", 65
    yield "Dump Tail AlignPackets [[Word [65] : B ~], ., A ~]", 66


def layout(work):
    tests = list(cases())
    arms = "".join(f"Main [{i}] => {expr}\n" for i, (expr, _) in enumerate(tests))
    program = run(COMPILER, (source() + arms).encode())
    assert program.returncode == 0 and program.stdout.startswith(MAGIC), program.stderr
    image = save(work / ("layout" + SUFFIX), program.stdout)
    observed = save(work / ("layout-trace" + SUFFIX), execute(variant.TRACER, (source() + arms).encode()))
    nil, pool = 0x02001000, 0x03000000
    for i, (expr, expected) in enumerate(tests):
        data = bytes([i])
        if isinstance(expected, bytes):
            p = run(image, data)
            assert p.returncode == 0 and p.stdout == expected, (expr, p.stdout, p.stderr)
        else:
            p = run(image, data)
            assert p.returncode == 1 and not p.stdout
            path = failure(data, observed)
            if expected:
                assert path[-1] == pool + expected * 256, (expr, path)
            else:
                assert path[1:] == (nil, 0, 0, 0), (expr, path)
    for selector, pad in ((254, b"\x02"), (255, b"\x03")):
        for size in range(6):
            for tags in product((0, 1), repeat=size):
                rows = bytes(b for i, tag in enumerate(tags) for b in (tag, 65 + i))
                p = run(image, bytes([selector]) + rows)
                expected = rows + (pad if sum(tags) % 2 else b"")
                assert p.returncode == 0 and p.stdout == expected, (tags, p.stdout, p.stderr)
    print("PASS", len(tests), "layout observations and 126 label/word permutations")


def fields(work):
    # Discovery checks instance paths before reading either source. Two
    # extra candidates defer the same path errors until the ordinary
    # reader inspects a field, independently of how the files were found.
    publication = Path("Compiler/Project/Publication.vt")
    candidates = b"""UnitRows
    [src, ['C']] => UnitRows [src, UnitAddress [['C', '!']]]
    [src, ['A']] => UnitRows [src, UnitAddress [['A', '/', '1']]]
"""
    compiler = variant.compiler(work, publication, candidates + publication.read_bytes())

    observed = save(work / ("observed" + SUFFIX), project(variant.TRACER, HOST, work)[0])

    def reject(owner, fragment, root="Main x => x\n", reverse=False, image=compiler):
        imports = [("Root", "Main"), (owner, "Aux")]
        if reverse:
            imports.reverse()
        units = [unit("Start", "Main", imports=imports), unit("Root", "Main", root),
                 unit(owner, "Aux", fragment, atoms="Aux")]
        data = packet(units, "Main", root="Start")
        p = run(image, data)
        assert p.returncode == 1 and not p.stdout
        return failure(data, observed if image == compiler else variant.OBSERVED)[-1]

    pool, heap = 0x03000000, 0x04000000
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


def main():
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        layout(work)
        fields(work)

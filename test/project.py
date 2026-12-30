"""Exercise public bindings, failure order and the compiler's file requests."""
import json
from pathlib import Path
import subprocess
import tempfile

from machine import rvstate


COMPILER = "build/Verto.elf"


def invoke(*args, data=b"", status=0):
    p = subprocess.run(args, input=data, capture_output=True, timeout=60)
    assert p.returncode == status, (args, p.returncode, p.stderr, data[:400])
    if status:
        assert not p.stdout, (args, p.stdout[:80])
    return p


def execute(work, image, expected):
    assert image.startswith(b"\x7fELF")
    program = work / "test.elf"
    program.write_bytes(image)
    output = invoke("build/run", program, data=b"AB").stdout
    assert output == expected, (output, expected)


def record(text):
    raw = text.encode()
    return str(len(raw)).encode() + b":" + raw + b","


def literal(value):
    if isinstance(value, str):
        # @Q deliberately fails only when the compiler asks for the spelling.
        return f"[{value[1]}Fault *]" if value.startswith("@") else json.dumps(value)
    return "[" + ", ".join(map(literal, value)) + "]" if value else "~"


def unit(owner, exports, body="", imports=(), atoms=""):
    return owner, exports, body, imports, atoms


def packet(units, entry):
    rows, files = [], []
    for i, (owner, exports, body, imports, atoms) in enumerate(units):
        file = f"U{i}.vt"
        rows.append([owner, [file] if body else [], atoms, imports, exports])
        if body:
            files.extend([file, body])
    script = "Main ~ => " + literal([["A", entry], rows]) + "\n"
    for name in "JKMQVZ":
        if name + "Fault" in script:
            script += f"{name}Fault ~ => ~\n"
    return b"\0" + record(script) + b"".join(map(record, files))


def bindings(work):
    def expect(units, result, entry="Run"):
        data = packet(units, entry)
        if isinstance(result, bytes):
            execute(work, invoke("build/run", COMPILER, data=data).stdout, result)
            return
        p = invoke("build/run", COMPILER, data=data, status=1)
        marker = json.loads(p.stderr)["marker"]
        if result is not None:
            assert marker == result, (marker, result, data)
        return marker

    def app(*imports):
        return unit("A", "Run", "Run x => x", imports)

    provider = unit("B", "Left", "Hidden x => ~\nLeft x => x")
    expect([unit("A", "Run", imports=[("B", "Left", "Run")]), provider], b"AB")
    expect([unit("A", "Run", "Run ~ => [89]\nRun x => Next ~", [("B", "Next")]),
            unit("B", "Next", "Next ~ => Run ~", [("A", "Run")])], b"Y")
    expect([unit("A", "", "Run x => x")], None)
    expect([unit("A", "Run Atom", "Run x => x", atoms="Atom")], None, "Atom")
    expect([unit("A", "Run Run", "Run x => x")], ord("R"))
    expect([unit("A", "Run Missing", "Run x => x")], ord("M"))
    expect([app(("B", "Left", "Alias"), ("B", "Left", "Alias")), provider], ord("A"))
    expect([app(("B", "Hidden", "Unused")), provider], ord("H"), "@Z")
    expect([app(("B", "Left", "Run")), unit("B", "@V")], ord("R"))
    expect([app(("B", "@Q", "Unused")), unit("B", "@V")], ord("V"))
    expect([app(("@K", "@Q", "Unused"))], ord("K"))
    expect([app(("Z", "@Q", "Unused"))], 0)
    expect([unit("A", "Run", "Run x => Missing x")], ord("Z"), "@Z")

    # Local arms are expanded for the entire group before comparing
    # its first head. A missing entry must not hide that earlier fault.
    bad_arm = "Run x => x\nOther a => a\n    [q, q :: x] => x"
    expect([unit("A", "Run", bad_arm)], ord("q"), "@Z")

    # Standalone selection has always observed heads as far as Platform
    # (or the end). A project first selects its exported entry instead.
    first = "Main x => Zulu x\n"
    bad_head = "Other [a :: y, a :: z] => [a]\n"
    platform = "Platform ~ => ~\n"
    for body, marker in ((first + bad_head, "a"), (first + bad_head + platform, "a"),
                         (first + platform + bad_head, "Z"), (platform + first + bad_head, "Z")):
        p = invoke("build/run", COMPILER, data=("\n" + body).encode(), status=1)
        assert json.loads(p.stderr)["marker"] == ord(marker), (body, p.stderr)
    expect([unit("A", "Main", first + bad_head)], ord("Z"), "Main")

    # Project-local projection rules must carry the source instance.
    # Read both fields and preserve each one through an edit to its sibling.
    cell = ("Run [s, f] => Inspect Cell { s f }\n"
            "Inspect c => [&c, #c, &(c { # => 77 }), #(c { & => 78 })]")
    expect([unit("A", "Run", cell)], b"ABAB")
    expect([unit("A", "Run", "Run x => Forward x", [("B", "Run", "Forward")]),
            unit("B", "Run", cell)], b"ABAB")

    # Empty interfaces reject without evaluating the query. The raw marker
    # may contain an address, so compare it only between equal-sized inputs.
    empty = []
    for name in "QJM":
        root = app(("B", "@" + name, "Unused"))
        empty.append(expect([root, unit("B", "", "Left x => x")], None))
        expect([root, provider], ord(name))
    assert len(set(empty)) == 1, empty

    # Reorder exports independently of imports, crossing several tree levels.
    names = ["A", "A0", "A00", "A000", "A01", "A1", "A10", "A11", "A111"]
    calls = ", ".join(n + " x" for n in names)
    root = unit("A", "Run", f"Run x => [{calls}]", [("B", " ".join(names))])
    body = "\n".join(f"{n} x => {i}" for i, n in enumerate(names, 65))
    for public in (names, names[::-1], names[3:] + names[:3]):
        expect([root, unit("B", " ".join(public), body)], b"ABCDEFGHI")

    # Closing the neighbouring alias must not change a completed binding.
    reads = [("B", "Odd", "Again"), ("B", "Even"), ("B", "Odd")]
    root = unit("A", "Run", "Run x => [Odd x, Even x, Again x]", reads)
    links = [("B", "One", "Odd"), ("B", "Two", "Even")]
    for public in ("Odd Even One Two", "One Two Odd Even", "Even One Odd Two"):
        expect([root, unit("B", public, "One _ => 65\nTwo _ => 66", links)], b"ABA")

    # B.A -> B.A0 -> C.A0 -> C.A00 -> B.A00. Only revisiting a binding
    # closes a loop. Completing the neighbouring Stop must leave it open.
    def chain(target):
        head = "Stop x => [!Token, ?Token]"
        return [unit("B", "A A0 A00 Stop", head,
                     [("B", "A0", "A"), ("C", "A0"), (*target, "A00")]),
                unit("C", "A00 A0 Stop", head, [("C", "A00", "A0"), ("B", "A00")])]

    first, second, probe = ("B", "A", "First"), ("C", "A00", "Second"), ("B", "Stop", "Probe")
    source = ("Run x => Equal [[First,Second,Probe],[First x,Second x,Probe x]]\n"
              "Equal [[a,a,a],[b,b,b]] => [89]\nEqual _ => [78]")
    for owner, expected in (("B", b"Y"), ("C", b"N")):
        graph = [unit("A", "Run", source, [probe, second, first]), *chain((owner, "Stop"))]
        expect(graph, expected)
        expect(graph[::-1], expected)
    bad = ("C", "@J", "Unused")
    for edge in (("B", "A"), ("B", "A0"), ("C", "A0"), ("C", "A00"), ("B", "A00")):
        # Imports close right to left, including unused ones, before the entry.
        expect([app(bad, first, probe), *chain(edge)], 253, "@Z")
        expect([app(first, bad, probe), *chain(edge)], ord("J"), "@Z")


def writes(image, register):
    state = rvstate.execute(image, *rvstate.parse_state({})[:2])
    assert state.status == 0, state.status
    for r in (5, 6, 9):
        assert state.regs[r] == (37 if r == register else 0), (register, state.regs)


def platforms(work):
    # The root re-exports a renamed entry. Its own platform must never
    # affect the implementation, even when the entry is a stream.
    root = unit("A", "Start", "Platform ~ => 99\n@Registers [a,b]", [("B", "Go", "Start")])
    relay = unit("B", "Go", imports=[("C", "Run", "Go")])

    def image(body, imports=(), providers=(), error=None):
        worker = unit("C", "Run", body, imports)
        data = packet([root, relay, worker, *providers], "Start")
        p = invoke("build/run", COMPILER, data=data, status=int(error is not None))
        if error:
            reason = invoke("build/run", COMPILER, data=b"\x02" + data).stdout
            assert reason.startswith(error.encode() + b" "), (body, reason)
        return p.stdout

    write = "Run [x] => x { # => 37 }\n"
    sites = "Platform ~ => [['x']]\n"
    location = "Location _ => ['R', 6]\n"
    fault = "Fault [_] => ~\n"
    many = "@Registers [" + ", ".join(f"r{i}" for i in range(24)) + "]\n"
    execute(work, image("Run x => x"), b"AB")
    execute(work, image(many + "Platform ~ => ~\nRun x => x"), b"AB")
    writes(image(write + "@Registers [x]"), 5)
    writes(image(many + write + sites + location), 6)
    # A spelling can denote an imported atom or a local identity. Only
    # a rule is callable. A renamed Location is an ordinary rule.
    provider = unit("D", "Token Place", "Place _ => ['R', 9]", atoms="Token")
    writes(image(write + sites, [("D", "Token", "Access"), ("D", "Place", "Location")],
                 [provider]), 9)
    writes(image(write + "@Registers [x]\nTag _ => !Platform"), 5)
    image(many + write, error="E01")
    image("Platform ~ => 99\nRun _ => Fault ~\n" + fault, error="E01")
    image("Platform ~ => [['x'], ~, [10]]\n" + write, error="E03")
    for rule, error in (("Access ['r', 'x'] => ['R', 5]", "E02"),
                        ("Access _ => ~", "E02"), ("Access _ => Fault ~", "E08")):
        image(sites + write + location + fault + rule, error=error)
    image(sites + "Run _ => ~\nAccess _ => Fault ~\n" + fault)


def projects(work):
    root = work / "inputs"
    trace = work / "request"
    controls = (root, "Build.vt", "Build", trace)

    def write(name, text):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())

    def build(expected, requests=None):
        p = invoke("build/supply", COMPILER, *controls, status=int(expected is None))
        if requests is not None:
            lines = p.stderr.decode().splitlines()
            keys = [line for line in lines if line.startswith(("read ", "run "))]
            assert keys == requests, keys
        if expected is not None:
            execute(work, p.stdout, expected)
        return p.stdout

    def check(status=0):
        invoke("build/supply", "--check", *controls, status=status)

    start = '["A","A",["App.vt","Expose"],~]'
    script = 'Build ~ => ["A","Run",[' + start + ']]\n'
    write("Build.vt", script)
    write("A/App.vt", 'Expose ~ => [["Run.vt"],~,[[[~,"B",["Plan.vt","Use"]],"Get","Read"]],"Run"]')
    write("A/Run.vt", "Run x => Read x")
    plan = 'Use ~ => [~,~,[[[~,"C",["Rules.vt","Expose"]],"Fetch","Get"]],"Get"]'
    write("B/Plan.vt", plan)
    for folder, value in (("C", 67), ("D", 68)):
        write(folder + "/Rules.vt", 'Expose ~ => [["Letter.vt"],~,~,"Fetch"]')
        write(folder + "/Letter.vt", f"Fetch _ => [{value}]")
    build(b"C", ["read A/App.vt", "read B/Plan.vt", "read C/Rules.vt",
                 "read C/Letter.vt", "read A/Run.vt"])
    write("A/Project.vt", "unused")
    check()
    write("Build.vt", script.replace(start, start + ',["C","D",["Rules.vt","Expose"],~]'))
    check(1)
    override = build(b"D")
    write("Build.vt", script)
    write("B/Plan.vt", plan.replace('"C"', '"D"'))
    local = build(b"D")
    assert local == override
    write("B/Plan.vt", plan)
    check(1)
    write("Build.vt", script.replace(start, start + "," + start))
    build(None)

    # Two owners share one physical file. Rebinding the port also shares identity.
    write("A/App.vt", 'Expose ~ => [["Run.vt"],~,[["Left","Q","X"],["Right","Q","Y"]],"Run"]')
    write("A/Run.vt", "Run x => Same [X x,Y x]\nSame [a,a] => [89]\nSame _ => [78]")
    write("Shared/API.vt", 'Use ~ => [["Body.vt"],~,~,"Q"]')
    write("Shared/Body.vt", "Q x => [!Token, ?Token]")
    left = '["Left","Shared",["API.vt","Use"],~]'
    for shared in (False, True):
        app = start.replace(",~]", ',[["Right","Left"]]]') if shared else start
        owners = [app, left] if shared else [app, left, left.replace("Left", "Right")]
        write("Build.vt", 'Build ~ => ["A","Run",[' + ",".join(owners) + ']]')
        build(b"Y" if shared else b"N",
              ["read A/App.vt", "read Shared/API.vt", "read Shared/Body.vt", "read A/Run.vt"])

    # The same worker file is instantiated twice. Only its Backend
    # port differs. The root sees neither of the worker's private names.
    write("A/App.vt", 'Expose ~ => [~,~,[["Left","Run","L"],["Right","Run","R"]],"L R"]')
    write("Shared/API.vt", 'Use ~ => [["Body.vt"],~,'
          '[["Backend","Sites","Platform"],["Backend","Map","Access"]],"Run"]')
    write("Shared/Body.vt", "Run [x] => x { # => 37 }\nLocation _ => Fault ~\nFault [_] => ~")
    owners = [start]
    for owner, backend, reg in (("Left", "Six", 6), ("Right", "Nine", 9)):
        write(backend + "/Map.vt", f"Sites ~ => [['x']]\nMap ['w','x'] => ['R',{reg}]")
        owners += [f'["{owner}","Shared",["API.vt","Use"],[["Backend","{backend}"]]]',
                   f'["{backend}","{backend}",[["Map.vt"],~,~,"Sites Map"],~]']
    for entry, reg in (("L", 6), ("R", 9)):
        write("Build.vt", f'Build ~ => ["A","{entry}",[' + ",".join(owners) + ']]')
        writes(invoke("build/supply", COMPILER, *controls).stdout, reg)

    # An inner generator consumes raw bytes before its caller runs.
    write("Build.vt", script + 'Copy ~ => ["Copy","Main",[["Copy","Copy",[["Exec.vt"],~,~,"Main"],~]]]')
    write("Copy/Exec.vt", "Main x => x")
    write("A/First", "Run x => [7")
    write("A/Last", b"9]\n;; \0\xff\n")
    inner = '[~,"Copy","Inner.vt",["First","Last"]]'
    outer = '[~,"Copy","Outer.vt",[' + inner + ']]'
    for fragment in (outer, inner + "," + inner, '[~,"Build","Loop.vt",~]'):
        write("A/App.vt", f'Expose ~ => [[{fragment}],~,~,"Run"]')
        if fragment == outer:
            build(b"O", ["read A/App.vt", "read A/First", "read A/Last", "read Copy/Exec.vt",
                         "run @/Build/A/Inner.vt", "run @/Build/A/Outer.vt"])
            assert trace.read_bytes().count(b"Run x => [79]\n;; \0\xff\n") == 2
            check()
        else:
            build(None)

    # Each refused path would resolve to a valid program if followed.
    write("A/Source.vt", "Run x => x")
    write("A/App.vt", 'Expose ~ => [["Source.vt"],~,~,"Run"]')
    build(b"AB")
    check()
    trace.write_bytes(trace.read_bytes()[:-1])
    check(1)
    (root / "A/Link.vt").symlink_to("Source.vt")
    (root / "A/Sub").symlink_to(".")
    for path in ('"Link.vt"', '[~,"./Sub","Source.vt"]', '"../A/Source.vt"'):
        write("A/App.vt", f'Expose ~ => [[{path}],~,~,"Run"]')
        build(None)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions are required")
    with tempfile.TemporaryDirectory() as directory:
        bindings(Path(directory))
        platforms(Path(directory))
        projects(Path(directory))
    print("Project bindings, observation order, direct dependencies and file requests passed")

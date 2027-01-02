"""Exercise public bindings, failure order and the compiler's file requests."""
import json
from pathlib import Path
import subprocess
import tempfile

from machine.packet import initial
from machine.states import octet
from native import COMPILER, MAGIC, SUFFIX, marker, run, save
from host import HOST, WINDOWS, component, generate, project as supply


def invoke(image, data=b"", status=0):
    p = run(image, data)
    assert p.returncode == status, (image, p.returncode, p.stderr, data[:400])
    if status:
        assert not p.stdout, (image, p.stdout[:80])
        p.marker = marker(data)
    return p


def execute(work, image, expected):
    assert image.startswith(MAGIC)
    program = save(work / ("test" + SUFFIX), image)
    output = invoke(program, data=b"AB").stdout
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


def packet(units, entry, root="A"):
    # Supply the inputs up front. Build still discovers the reachable
    # instances and their order through each descriptor's direct imports.
    settings, files = [], []
    for owner, exports, body, imports, atoms in units:
        descriptor = [["Body.vt"] if body else [], atoms, imports, exports]
        settings.append([owner, owner, descriptor, []])
        if body:
            files.extend([owner + "/Body.vt", body])
    script = "Build ~ => " + literal([root, entry, settings]) + "\n"
    for name in "JKMQVZ":
        if name + "Fault" in script:
            script += f"{name}Fault ~ => ~\n"
    return b"\x01" + record("Build") + record(script) + b"".join(map(record, files))


def project_image(data):
    reply = invoke(COMPILER, data=data).stdout
    assert reply.startswith(b"\0" + MAGIC), reply[:80]
    return reply[1:]


def bindings(work):
    def expect(units, result, entry="Run", root="A"):
        data = packet(units, entry, root)
        if isinstance(result, bytes):
            execute(work, project_image(data), result)
            return
        p = invoke(COMPILER, data=data, status=1)
        marker = p.marker
        if result is not None:
            assert marker == result, (marker, result, data)
        return marker

    def app(*imports):
        return unit("A", "Run", "Run x => x", imports)

    definitions = "Hidden x => ~\nLeft x => x"
    provider = unit("B", "Left", definitions)
    expect([unit("A", "Run", imports=[("B", "Left", "Run")]), provider], b"AB")
    expect([unit("A", "Run", "Run ~ => ['Y']\nRun x => Next ~", [("B", "Next")]),
            unit("B", "Next", "Next ~ => Run ~", [("A", "Run")])], b"Y")
    expect([unit("A", "")], None)
    expect([unit("A", "", "Run x => x")], None)
    expect([unit("A", "Run Atom", "Run x => x", atoms="Atom")], None, "Atom")
    expect([unit("A", "Run Run", "Run x => x")], ord("R"))
    expect([unit("A", "Run Missing", "Run x => x")], ord("M"))
    expect([app(("B", "Left", "Alias"), ("B", "Left", "Alias")), provider], ord("A"))

    # Check local names against aliases from the last declaration back to the first.
    # Here an imported alias conflicts with both a head and a private name.
    aliases = [("B", "@Q", "Tag"), ("B", "@J", "Olive"), ("B", "Left", "Leaf")]
    defs = ["Run x => x", "Leaf !Tag => ~", "Olive x => x"]
    for lines, first in ((defs, "O"), (defs[::-1], "T")):
        expect([unit("A", "Run", "\n".join(lines), aliases), provider], ord(first))

    # The first row in an empty environment needs no local spelling.
    # Closing it asks for the remote word. An export or a second declaration
    # can instead force the export spelling or the alias first.
    vocabulary = unit("B", "First Last", atoms="First Last")
    for body, public, first in (("", "", "Q"), ("", "@V", "V"), ("Run x => x", "Run", "K")):
        expect([unit("A", public, body, [("B", "@Q", "@K")]), vocabulary], ord(first), "@Z")
    for words, first in (("First Last First Last", "L"), ("Last First Last First", "F")):
        expect([app(("B", words)), vocabulary], ord(first))

    # A shared prefix copied into two arms has one site. An imported
    # name still conflicts even when its provider exports a shared word.
    copied = "Main _ => First ?T\nFirst !T\n    => ['Y']\n    => ['N']"
    nested = ("Main x => Check [[!T,T],?T]\nCheck [[v,v],w] => [Same [v,w]]\n"
              "Same [a,a] => 'Y'\nSame _ => 'N'")
    for body, result, imported in ((copied, b"Y", ord("T")), (nested, b"N", b"N")):
        image = invoke(COMPILER, data=f"T0 T T0 T\n{body}".encode()).stdout
        execute(work, image, result)
        expect([unit("A", "Main", body, atoms="T T0")], result, "Main")
        imports = [("B", "First", "T")]
        expect([unit("A", "Main", body, imports), vocabulary], imported, "Main")

    # Each terminal remains distinct from its extensions, including
    # when the same rows become an interface and then local aliases.
    words = "Read Read0 Read01"
    reader = unit("B", words, "Read _ => 'A'\nRead0 _ => 'B'\nRead01 _ => 'C'")
    expect([unit("A", "Run", "Run x => [Read01 x,Read x,Read0 x]", [("B", words)]),
            reader], b"CAB")

    # External words and project spellings must survive ordinary punctuation
    # decoding. Even unused aliases and shared names are declarations.
    for word in ("|", "&", "a&b", "a|b", "x->y", "x<-y", "//Bad", "x//y"):
        for source in (f"\nMain x => x\n{word} x => x", f"{word}\nMain x => x"):
            invoke(COMPILER, data=source.encode(), status=1)
        expect([app(("B", "Left", word)), provider], None)
        expect([unit("A", "Run", "Run x => x", atoms=word)], None)
    for word in ("A/B", "A+B", "-Z"):
        expect([unit("A", word, imports=[("B", "Left", word)]), provider], b"AB", word)
    bad = invoke(COMPILER, data=b"9abc Q|Y\nMain x => x", status=1)
    assert bad.marker == ord("9")
    for first in ("Run", "Missing"):
        expect([unit("A", f"Run {first} Q|Y", "Run x => x")], ord(first[0]))

    # A local declaration forces the spelling of a lone shared word.
    # Without a local, the export can fail first. With two shared words
    # the second insertion asks for the new spelling before the old one.
    expect([unit("A", "2xyz", atoms="1abc")], ord("2"))
    for words, public, first in (("1abc", "2xyz", "1"), ("1abc", "Run", "1"),
                                 ("1abc", "@V", "V"), ("1abc 2xyz", "Run Run", "2"),
                                 ("2xyz 1abc", "Run Run", "1"), ("Run Run 1abc", "Run", "R")):
        expect([unit("A", public, "Run x => x", atoms=words)], ord(first))

    # A local definition shadows the outer word in either form of source.
    # Repeating a word in the standalone vocabulary still denotes that word.
    for name, body, output in (
        ("Head", "Main x => Head x\nHead ~ => ~\nHead x => x", b"AB"),
        ("Tag", "Main _ => Read ?Tag\nRead !Tag => ['Y']", b"Y"),
    ):
        image = invoke(COMPILER, data=f"{name} {name}\n{body}".encode()).stdout
        execute(work, image, output)
        expect([unit("A", "Main", body, atoms=name)], output, "Main")

    # A shadowing ! declaration keeps the private identity of its instance.
    # Removing it exposes the same external word in both instances.
    same = "Run _ => Same [X ~,Y ~]\nSame [a,a] => ['Y']\nSame _ => ['N']"
    for origin, expected in (("!Tag", b"N"), ("?Tag", b"Y")):
        workers = [unit(w, "Get", "Get _ => " + origin, atoms="Tag") for w in "BC"]
        root = unit("A", "Run", same, [("B", "Get", "X"), ("C", "Get", "Y")])
        expect([root, *workers], expected)
        expect([root, workers[0], unit("C", "Get", imports=[("B", "Get")])], b"Y")

    # Finish local declarations before importing, and the import group
    # before duplicate checks. A separate alias delays the remote spelling.
    twice = [("B", "Left", "Other")] * 2
    local = "Run _ => Missing ~\nOne !Tag => ~"
    for body, imports, first in ((local + "\nTwo !Tag => ~", twice, "T"),
                                 (local, twice, "O"), (local, [], "A")):
        expect([unit("A", "Run", body, imports, "Apple Apple"),
                *([provider] if imports else [])], ord(first))
    for edge, first in ((("B", "@Q"), "Q"), (("B", "@Q", "Alias"), "O")):
        expect([app(*twice, edge), provider], ord(first))
    expect([unit("A", "Run", "Run x => x", [("B", "Left")], "Left"), provider], ord("L"))

    # A reaches B first. B's first real head demands the entry, or its
    # invalid export fails before any conflicting binding in A.
    private = app(("B", "Hidden", "Unused"))
    conflict = app(("B", "Left", "Run"))
    expect([private, provider], ord("Z"), "@Z")
    expect([conflict, unit("B", "@V")], ord("V"))
    # With mutual imports, changing just the root reverses the order.
    back = [("A", "Run")]
    for root, hidden, duplicate in (("A", "Z", "V"), ("B", "H", "R")):
        expect([private, unit("B", "Left", definitions, back)], ord(hidden), "@Z", root)
        expect([conflict, unit("B", "@V", imports=back)], ord(duplicate), root=root)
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
        p = invoke(COMPILER, data=("\n" + body).encode(), status=1)
        assert p.marker == ord(marker), (body, p.stderr)
    expect([unit("A", "Main", first + bad_head)], ord("Z"), "Main")

    # Project-local projection rules must carry the source instance.
    # Read both fields and preserve each one through an edit to its sibling.
    cell = ("Run [s, f] => Inspect Cell { s f }\n"
            "Inspect c => [&c, #c, &(c { # => 'M' }), #(c { & => 'N' })]")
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
    body = "\n".join(f"{n} x => {octet(i)}" for i, n in enumerate(names, 65))
    for public in (names, names[::-1], names[3:] + names[:3]):
        expect([root, unit("B", " ".join(public), body)], b"ABCDEFGHI")

    # Closing the neighbouring alias must not change a completed binding.
    reads = [("B", "Odd", "Again"), ("B", "Even"), ("B", "Odd")]
    root = unit("A", "Run", "Run x => [Odd x, Even x, Again x]", reads)
    links = [("B", "One", "Odd"), ("B", "Two", "Even")]
    for public in ("Odd Even One Two", "One Two Odd Even", "Even One Odd Two"):
        expect([root, unit("B", public, "One _ => 'A'\nTwo _ => 'B'", links)], b"ABA")

    # B.A -> B.A0 -> C.A0 -> C.A00 -> B.A00. Only revisiting a binding
    # closes a loop. Completing the neighbouring Stop must leave it open.
    def chain(target, extra=()):
        head = "Stop x => [!Token, ?Token]"
        return [unit("B", "A A0 A00 Stop", head,
                     [("B", "A0", "A"), ("C", "A0"), (*target, "A00"), *extra]),
                unit("C", "A00 A0 Stop", head, [("C", "A00", "A0"), ("B", "A00")])]

    first, second, probe = ("B", "A", "First"), ("C", "A00", "Second"), ("B", "Stop", "Probe")
    source = ("Run x => Equal [[First,Second,Probe],[First x,Second x,Probe x]]\n"
              "Equal [[a,a,a],[b,b,b]] => ['Y']\nEqual _ => ['N']")
    for owner, expected in (("B", b"Y"), ("C", b"N")):
        graph = [unit("A", "Run", source, [probe, second, first]), *chain((owner, "Stop"))]
        expect(graph, expected)
        expect(graph[::-1], expected)
    bad = ("C", "@J", "Unused")
    for edge in (("B", "A"), ("B", "A0"), ("C", "A0"), ("C", "A00"), ("B", "A00")):
        # With A as root, the provider cycle fails before either import
        # order in A can demand the invalid spelling.
        expect([app(bad, first, probe), *chain(edge)], 253, "@Z")
        expect([app(first, bad, probe), *chain(edge)], 253, "@Z")
        # C reaches B, then B reaches A. A closes its imports right to
        # left, including unused ones, before observing the entry.
        expect([app(bad, first, probe), *chain(edge, back)], 253, "@Z", root="C")
        conflict = [app(first, bad, probe), *chain(edge, back)]
        expect(conflict, 253, "@Z", root="A")
        expect(conflict, ord("J"), "@Z", root="C")

    # A second visit to an instance may enter a different slot. Only a
    # repeated pair of instance and slot closes the alias cycle.
    source = ("Run _ => [Same [X,Y], Same [X ~,Y ~], Same [X ~,Z ~]]\n"
              "Same [a,a] => 'Y'\nSame _ => 'N'")
    a = unit("A", "Run", source, [("B", "Get", "X"), ("B", "Make", "Y"), ("F", "Make", "Z")])
    for stop, expected in ((("B", "Make"), b"YYN"), (("F", "Make"), b"NNY"), (("D", "Get"), 253)):
        graph = [a]
        for here, child in zip("BCDEF", "CDEFB"):
            get = "Step" if here == "F" else "Get"
            step = stop if here == "F" else (child, "Step")
            graph.append(unit(here, "Get Step Make", "Make _ => !Tag",
                              [(*step, "Step"), (child, get, "Get")]))
        expect(graph, expected)

    # Capturing a provider must not open an unrelated interface.
    imports = [("B", "Get", "Run"), ("D", "Get", "X"), ("E", "Get", "Y"), ("C", "@Q", "Unused")]
    workers = [unit(owner, "Get", "Get x => x") for owner in "BDE"]
    for edges, first in ((imports, "Z"), (imports[::-1], "V")):
        expect([unit("A", "Run", imports=edges), *workers, unit("C", "@V")], ord(first), "@Z")

    # The same group has one provider and a stable interface on either
    # side of a power-of-two boundary in the publication order.
    exports = [f"Get{i}" for i in range(9)]
    words = " ".join(exports)
    calls = ", ".join(f"{key} x" for key in exports)
    getters = "\n".join(f"{key} _ => {octet(65 + i)}" for i, key in enumerate(exports))
    worker = unit("B", words, getters)
    others = [unit(f"D{i}", f"F{i}", atoms=f"F{i}") for i in range(16)]
    rest = [(owner, name) for owner, name, *_ in others]
    group = [("B", words)]
    relay = f"Run x => [{calls}]"
    for edges in (group + rest, rest + group):
        expect([unit("A", "Run", relay, edges), worker, *others], b"ABCDEFGHI")

    # B needs A before A has been published. All nine names must be
    # read from A even when the entry itself is supplied by B.
    root = unit("A", "Run " + words, getters, rest + [("B", "Run")])
    expect([root, *others, unit("B", "Run", relay, [("A", words)])], b"ABCDEFGHI")


def writes(image, register):
    state = initial(image)
    assert state.status == 0, state.status
    for r in (5, 6, 9):
        assert state.regs[r] == (37 if r == register else 0), (register, state.regs)


def platforms(work):
    # The root re-exports a renamed entry. Its own platform must never
    # affect the implementation, even when the entry is a stream.
    root = unit("A", "Start", "Platform ~ => *\n@Registers [a,b]", [("B", "Go", "Start")])
    relay = unit("B", "Go", imports=[("C", "Run", "Go")])

    def image(body, imports=(), providers=(), error=None):
        worker = unit("C", "Run", body, imports)
        data = packet([root, relay, worker, *providers], "Start")
        if not error:
            return project_image(data)
        invoke(COMPILER, data=data, status=1)
        reason = invoke(COMPILER, data=b"\x02" + data).stdout
        assert reason.startswith(error.encode() + b" "), (body, reason)

    write = "Run [x] => x { # => (*..*.*) }\n"
    sites = "Platform ~ => [['x']]\n"
    location = "Location _ => ['R', (.**.....)]\n"
    fault = "Fault [_] => ~\n"
    many = "@Registers [" + ", ".join(f"r{i}" for i in range(24)) + "]\n"
    execute(work, image("Run x => x"), b"AB")
    execute(work, image(many + "Platform ~ => ~\nRun x => x"), b"AB")
    # C imports its platform under a local name. Neither the root's
    # nor the driver's own Platform can replace it. Pass C's Run to Step.
    driver = unit("D", "Select", 'Select ~ => Step\nStep [main, _, put : _] => put main "X"\nPlatform ~ => *')
    execute(work, image("Run [x] => [x, x]\n@Registers [x]", [("D", "Select", "Platform")],
                        [driver]), b"XX")

    # The driver may ignore its first argument. It still needs a rule
    # there, even when an external or local atom has the right spelling.
    step = b'Platform ~ => Step\nStep [_, _, put : _] => put "A"\n'
    for header, body in ((b"", b""), (b"Main", b""), (b"", b"Tag _ => !Main")):
        invoke(COMPILER, header + b"\n" + step + body, 1)
    for entry in (b"Main [_] => ~\n", b"Main _ => Fault ~\nFault [_] => ~\n"):
        for source in (entry + step, step + entry):
            execute(work, invoke(COMPILER, b"\n" + source).stdout, b"A")

    writes(image(write + "@Registers [x]"), 5)
    writes(image(many + write + sites + location), 6)
    # A spelling can denote an imported atom or a local identity. Only
    # a rule is callable. A renamed Location is an ordinary rule.
    provider = unit("D", "Token Place", "Place _ => ['R', (*..*....)]", atoms="Token")
    writes(image(write + sites, [("D", "Token", "Access"), ("D", "Place", "Location")],
                 [provider]), 9)
    writes(image(write + "@Registers [x]\nTag _ => !Platform"), 5)
    image(many + write, error="E01")
    image("Platform ~ => *\nRun _ => Fault ~\n" + fault, error="E01")
    image("Platform ~ => [['x'], ~, [(.*.*....)]]\n" + write, error="E03")
    for rule, error in (("Access ['r', 'x'] => ['R', (*.*.....)]", "E02"),
                        ("Access _ => ~", "E02"), ("Access _ => Fault ~", "E08")):
        image(sites + write + location + fault + rule, error=error)
    image(sites + "Run _ => ~\nAccess _ => Fault ~\n" + fault)


def request(script, goal="Build"):
    return b"\x01" + record(goal) + record(script)


def projections(work):
    # Use one rule body in all four contexts. The Test result is required,
    # but a capture inside that rule need not demand its subject.
    # Subject, pattern, selected body, fallback body, success.
    cases = (
        ("Fault ~", "#x", "*", ".", True),
        ("Fault ~", "#_", "*", ".", True),
        ("Fault ~", "#x", "Drop x", ".", True),
        ("Fault ~", "#x", "x", ".", False),
        ("Fault ~", "#~", "*", ".", False),
        ("Fault ~", "&x", "*", ".", False),
        ("[Fault ~, .]", "[#x, *]", ".", "*", True),  # miss, then fallback
        ("[Fault ~, .]", "[#*, *]", "*", ".", False),
        ("[*, ., Fault ~]", "#[* : _]", "*", ".", False),
        ("Cell { (Fault ~) [*, ., Fault ~] }", "#[* : _]", "*", ".", True),
        ("Cell { ~ (Cell { ~ * }) }", "##x", "x", ".", True),
        ("Cell { ~ [Cell { ~ * }] }", "#[#x]", "x", ".", True),
    )
    for term, pattern, result, fallback, success in cases:
        rules = (f"\nTest ~ => Probe ({term})\nProbe {pattern} => {result}\n"
                 f"Probe _ => {fallback}\nFault [_] => ~\nDrop _ => *\n")
        # A failed computation can stop compilation or fail at run time,
        # depending on which interface first requires the result.
        stream = ('\nMain _ => Emit Test ~\nEmit * => "Y"' + rules).encode()
        program = save(work / ("probe" + SUFFIX), invoke(COMPILER, stream).stdout)
        assert invoke(program, status=int(not success)).stdout == (b"Y" if success else b"")
        platform = ('\nPlatform ~ => Stream Test ~\nStream * => ~\nMain _ => "Y"' + rules).encode()
        machine = ('\n@Registers [z]\nMain [z] => z { # => Test ~ }' + rules).encode()
        build = request('Build ~ => Describe Test ~\n'
                        'Describe * => ["A","Run",[["A","A",[["Body.vt"],~,~,"Run"],~]]]' + rules)
        if success:
            execute(work, invoke(COMPILER, platform).stdout, b"Y")
            state = initial(invoke(COMPILER, machine).stdout)
            assert (state.status, state.regs[5]) == (0, 1)
            assert invoke(COMPILER, build).stdout == b"\1A/Body.vt\0"
        else:
            for data in (platform, machine, build):
                invoke(COMPILER, data, 1)
            assert invoke(COMPILER, b"\2" + machine).stdout.startswith(b"E08 ")
    print("PASS projection demand in four contexts", len(cases))


def replies(work):
    def reply(data, status=0):
        return invoke(COMPILER, data=data, status=status)

    # A query observes only the platform result it needs. It can stop
    # before the stream backend checks a reference, or fail before
    # obtaining a platform result at all.
    for source, expected in (
        (b"\nMain x => Missing x", b"OK"),
        (b"\nPlatform ~ => [~, ~]\nMain x => x", b"E01"),
        (b"\nPlatform ~ => [~]\nMain ~ => [Cell { ['R', (*.*.....)] * }, Cell { ['R', (*.*.....)] (*.) }]", b"E04"),
        (b"\nPlatform ~ => Fault ~\nFault [_] => ~\nMain x => x", None),
    ):
        reply(source, 1)
        if expected is None:
            reply(b"\2" + source, 1)
        else:
            assert reply(b"\2" + source).stdout.split()[:1] == [expected]

    # Both modes need the same file before checking the local scope.
    # Isolate each fault before checking their relative observation order.
    for shared, exports, first in (("", "Run", None), ("1abc", "Run", "1"),
                                   ("", "Run Run", "R"), ("1abc", "Run Run", "1")):
        data = request("Build ~ => " + literal(["A", "Run", [
            ["A", "A", [["Body.vt"], shared, [], exports], []]]]))
        complete = data + record("A/Body.vt") + record("Run x => x")
        for prefix in (b"", b"\2"):
            assert reply(prefix + data).stdout == b"\1A/Body.vt\0"
            if first:
                assert reply(prefix + complete, 1).marker == ord(first)
            elif prefix:
                assert reply(prefix + complete).stdout == b"OK"
            else:
                execute(work, project_image(complete), b"AB")

    # Check the outer constructor of the root before the tuple tail.
    # The root's spelling and the entry are still suspended.
    faults = "\nQFault ~ => ~\nKFault ~ => ~\n"
    for shape, first in (("[QFault * : KFault *]", "Q"), ("[[QFault *] : KFault *]", "K"),
                         ("[~ : KFault *]", "K"), ("[QFault *, KFault *]", "Q")):
        result = reply(request("Build ~ => " + shape + faults), 1)
        assert result.marker == ord(first), (shape, result.stderr)

    # Registration must wait for the root path. Reject duplicate registrations
    # by their own first byte. Comparing a complete prefix does not read the
    # first extra byte of an unrelated owner.
    def setting(name):
        return [name, "App", ["Missing.vt", "Main"], []]

    def lookup(key, *owners, status=1):
        data = request("Build ~ => " + literal([key, "Run", list(map(setting, owners))]) + faults)
        result = reply(data, status)
        return result.marker if status else result.stdout

    assert lookup("App", "App", "App!", status=0) == b"\1App/Missing.vt\0"
    assert lookup("App", "@Q", "@K") == ord("K")
    assert lookup("App", "App", "App") == ord("A")
    assert lookup("App/2", "App", "@Q", "App") == lookup("App/2", "App")

    # Once descriptors are complete, request sources in dependency
    # completion order. Each repeated instance contributes only once.
    for first, second in (("B", "C"), ("C", "B")):
        imports = [(first, "Make", "X"), (second, "Make", "Y"), (first, "Make", "Z")]
        rows = [["A", "A", [["Run.vt"], [], imports, "Run"], []],
                *[[key, key, [["Body.vt"], [], [], "Make"], []] for key in ("B", "C")]]
        data = request("Build ~ => " + literal(["A", "Run", rows]))
        expected = f"\1{first}/Body.vt\0{second}/Body.vt\0A/Run.vt\0".encode()
        assert reply(data).stdout == reply(b"\2" + data).stdout == expected
        rows[1][2][0] = ["@Q"]
        rows[2][2][0] = ["@K"]
        data = request("Build ~ => " + literal(["A", "Run", rows]) + faults)
        assert reply(data, 1).marker == ord("Q" if first == "B" else "K")

    # The same file defines four private identities. Slot can target a parent
    # still being visited, this unit, a sibling or a nested child. Its broken
    # default stays suspended. Reordering edges revisits finished providers.
    run = ("Run _ => [Same [X ~,Make ~], Same [X ~,B ~], Same [X ~,Y ~], Same [X ~,Z ~]]\n"
           "Same [a,a] => 'Y'\nSame _ => 'N'")
    links = [("./B", "Get", "X"), ("/A/B", "Make", "B"),
             ("./BC", "Make", "Y"), ("./B/C", "Make", "Z")]
    for target, expected in (("A", b"YNNN"), ("A/B", b"NYNN"),
                             ("A/BC", b"NNYN"), ("A/B/C", b"NNNY")):
        edges = links[::-1] if target.startswith("A/B/") else links
        selected = [([[], "Slot", ["@Q", "@Q"]], "Make", "Get")]
        owners = [
            ["A", "S", [["Run.vt", "Body.vt"], [], edges, "Run Make"], []],
            ["A/B", "S", [["Body.vt"], [], selected, "Make Get"], [["Slot", target]]],
            *[[key, "S", [["Body.vt"], [], [], "Make"], []] for key in ("A/BC", "A/B/C")],
        ]
        data = request("Build ~ => " + literal(["A", "Run", owners]) + faults)
        data += record("S/Run.vt") + record(run) + record("S/Body.vt") + record("Make _ => !Tag")
        execute(work, project_image(data), expected)

    # Pending reads and the innermost producer have identical replies
    # for an image and a diagnostic. Only the final observation differs.
    build = 'Build ~ => ["A","Run",[["A","App",[[[~,"Copy","Slot",["Part"]]],~,~,"Run"],~]]]\n'
    copy = 'Copy ~ => ["B","Main",[["B","Lib",[["Copy.vt"],~,~,"Main"],~]]]'
    data = request(build + copy)
    source = "Run x => x"
    for expected, key, value in ((b"\1App/Part\0", "App/Part", source),
                                 (b"\1Lib/Copy.vt\0", "Lib/Copy.vt", "Main x => x")):
        assert reply(data).stdout == reply(b"\2" + data).stdout == expected
        data += record(key) + record(value)
    message = reply(data).stdout
    assert reply(b"\2" + data).stdout == message
    prefix = b"\2@/Build/A/Slot\0" + source.encode() + b"\0\0"
    assert message.startswith(prefix + MAGIC)
    generator = save(work / ("copy" + SUFFIX), message[len(prefix):])
    payload = b"\0" * 65536 + bytes(range(256)) + b"\0"
    assert generate(payload.replace(b"\0", b"\0\1") + b"\0\0" + generator.read_bytes()) == payload
    for malformed in (b"text", b"x\0", b"\0\2", b"\0\1", b"\0\0"):
        try:
            generate(malformed)
        except ValueError:
            continue
        raise AssertionError("invalid generator frame accepted")
    output = invoke(generator, data=source.encode()).stdout
    data += record("@/Build/A/Slot") + record(output.decode())
    execute(work, project_image(data), b"AB")
    assert reply(b"\2" + data).stdout == b"OK"

    # The missing input takes priority over the absent producer.
    data = request(build.replace("Copy", "Absent"))
    assert reply(data).stdout == b"\1App/Part\0"
    result = reply(data + record("App/Part") + record(source), 1)
    assert result.marker == ord("A")

    # A target must yield a project even when it is used as a producer.
    catalog = 'Copy ~ => [~, "Reverse Position"]'
    reply(request(catalog, "Copy"), 1)
    reply(request(build + catalog) + record("App/Part") + record(source), 1)
    # An obsolete response must not be mistaken for a completed build.
    fake = save(work / ("reply" + SUFFIX), reply(b"\nMain _ => [(**......), 'A']\n").stdout)
    (work / "Build.vt").write_text(build + catalog)
    try:
        supply(fake, "Build", work)
    except ValueError as refused:
        assert "invalid response" in str(refused)
    else:
        raise AssertionError("obsolete response accepted")

    # No input path accepts a preassembled project, including diagnostics.
    script = 'Main ~ => [["A","Run"],[["A",["r"],~,~,"Run"]]]\n'
    old = b"\0" + record(script) + record("r") + record(source)
    reply(old, 1)
    reply(b"\2" + old, 1)


def projects(work):
    root = work / "inputs"
    trace = work / "request"

    def write(name, text):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())

    def build(expected, requests=None, marker=None):
        log = []
        try:
            image, packet, _ = supply(COMPILER, "Build", root, generators=True, log=log)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            if expected is not None:
                raise
            if marker is not None:
                assert isinstance(error, subprocess.CalledProcessError)
                assert invoke(COMPILER, error.packet, 1).marker == marker
            image = None
        else:
            assert expected is not None
            trace.write_bytes(packet)
            execute(work, image, expected)
        if requests is not None:
            assert log == requests, log
        return image

    def check(status=0):
        # Rebuild from the actual files. Also checks generated slots and
        # truncated transcripts without trusting a cached producer reply.
        current = supply(COMPILER, "Build", root, generators=True)[1]
        assert (current != trace.read_bytes()) == bool(status)

    # Compare the native filesystem transport with direct packet supply.
    for folder, leaf in (("MyLib", "Main.vt"), ("my-lib", "Main.vt"), ("MyLib", "_"),
                         ("my-lib", ".source file")):
        key = folder + "/" + leaf
        script = f'Build ~ => ["A","Run",[["A","{folder}",[["{leaf}"],~,~,"Run"],~]]]'
        write("Build.vt", script)
        write(key, "Run x => x")
        packet = request(script) + record(key) + record("Run x => x")
        assert build(b"AB", ["read " + key]) == project_image(packet)

    forbidden = ["", ".", "..", "/absolute", "a/b", "a\0b"]
    if HOST == WINDOWS:
        forbidden += ["C:drive", "a:r", "a\\b", "con.vt", "AUX ", "LPT1", "NUL .vt", "x.", "x "]
    for name in forbidden:
        try:
            component(name)
        except ValueError:
            continue
        raise AssertionError(("unsafe component", name))

    start = '["A","A",["App.vt","Expose"],~]'
    script = 'Build ~ => ["A","Run",[' + start + ']]\n'
    write("Build.vt", script)
    write("A/App.vt", 'Expose ~ => [["Run.vt"],~,[[[~,"B",["Plan.vt","Use"]],"Get","Read"]],"Run"]')
    write("A/Run.vt", "Run x => Read x")
    plan = 'Use ~ => [~,~,[[[~,"C",["Rules.vt","Expose"]],"Fetch","Get"]],"Get"]'
    write("B/Plan.vt", plan)
    for folder, value in (("C", 67), ("D", 68)):
        write(folder + "/Rules.vt", 'Expose ~ => [["Letter.vt"],~,~,"Fetch"]')
        write(folder + "/Letter.vt", f"Fetch _ => [{octet(value)}]")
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
    write("A/Run.vt", "Run x => Same [X x,Y x]\nSame [a,a] => ['Y']\nSame _ => ['N']")
    write("Shared/API.vt", 'Use ~ => [["Body.vt"],~,~,"Q"]')
    write("Shared/Body.vt", "Q x => [!Token, ?Token]")
    left = '["Left","Shared",["API.vt","Use"],~]'
    for shared in (False, True):
        app = start.replace(",~]", ',[["Right","Left"]]]') if shared else start
        owners = [app, left] if shared else [app, left, left.replace("Left", "Right")]
        write("Build.vt", 'Build ~ => ["A","Run",[' + ",".join(owners) + ']]')
        build(b"Y" if shared else b"N",
              ["read A/App.vt", "read Shared/API.vt", "read Shared/Body.vt", "read A/Run.vt"])

    # A replacement can use B's direct route even when C comes first.
    # Neither C's invalid default nor an unrelated instance supplies B.
    def redirect(edges, target="B", extra=""):
        binding = start.replace(",~]", f',[["C",{literal(target)}]]]')
        write("Build.vt", script.replace(start, binding + extra) + "KFault ~ => ~")
        write("A/App.vt", 'Expose ~ => [["Run.vt"],~,[' + ",".join(edges) +
              '],"Run"]\nZFault ~ => ~\nPart [x,y] => [x,y,ZFault *]')

    c = '[[~,"C",[ZFault *, ZFault *]],"Q","Y"]'
    b = '[[~,"B",["API.vt","Use"]],"Q","X"]'
    for prefix, ref in (("", '"B"'), ("Lib/", '["Lib","B"]')):
        write(prefix + "B/API.vt", 'Use ~ => [["Body.vt"],~,~,"Q"]')
        write(prefix + "B/Body.vt", "Q x => [!Token, ?Token]")
        direct = b.replace('"B"', ref)
        for edges in ([direct, c], [c, direct]):
            redirect(edges)
            build(b"Y", ["read A/App.vt", f"read {prefix}B/API.vt",
                         f"read {prefix}B/Body.vt", "read A/Run.vt"])
    redirect([c], extra=',["B","Shared",["API.vt","Use"],~]')
    write("A/Run.vt", "Run x => x")
    build(b"AB", ["read A/App.vt", "read Shared/API.vt", "read Shared/Body.vt", "read A/Run.vt"])
    redirect([c])
    build(None, ["read A/App.vt"])
    redirect([c, b.replace('"B"', '"B!"')], "BB")
    build(None, ["read A/App.vt"], marker=0)
    redirect([c, b.replace('["API.vt","Use"]', '[ZFault *, ZFault *]')])
    build(None, ["read A/App.vt"], marker=ord("Z"))

    # Read the edge names before looking up the replacement. Only a
    # matching prefix requires the next byte of a computed candidate.
    redirect([c, b.replace('"B"', 'ZFault *')], "@K")
    build(None, ["read A/App.vt"], marker=ord("Z"))
    for key, marker in (("D/X", 0), ("B/X", ord("Z"))):
        redirect([c, b.replace('"B"', 'Part "B/"')], key)
        build(None, ["read A/App.vt"], marker=marker)

    # Two actual declarations must still agree even if one served a redirect.
    redirect([c, b, b.replace('"B"', '["Lib","B"]').replace('"X"', '"Z"')])
    build(None, ["read A/App.vt"])

    # The same worker file is instantiated twice. Only its Backend
    # port differs. The root sees neither of the worker's private names.
    write("A/App.vt", 'Expose ~ => [~,~,[["Left","Run","L"],["Right","Run","R"]],"L R"]')
    write("Shared/API.vt", 'Use ~ => [["Body.vt"],~,'
          '[["Backend","Sites","Platform"],["Backend","Map","Access"]],"Run"]')
    write("Shared/Body.vt", "Run [x] => x { # => (*..*.*) }\nLocation _ => Fault ~\nFault [_] => ~")
    owners = [start]
    for owner, backend, reg in (("Left", "Six", 6), ("Right", "Nine", 9)):
        write(backend + "/Map.vt", f"Sites ~ => [['x']]\nMap ['w','x'] => ['R',{octet(reg)}]")
        owners += [f'["{owner}","Shared",["API.vt","Use"],[["Backend","{backend}"]]]',
                   f'["{backend}","{backend}",[["Map.vt"],~,~,"Sites Map"],~]']
    for entry, reg in (("L", 6), ("R", 9)):
        write("Build.vt", f'Build ~ => ["A","{entry}",[' + ",".join(owners) + ']]')
        writes(supply(COMPILER, "Build", root)[0], reg)

    # An inner generator consumes raw bytes before its caller runs.
    write("Build.vt", script + 'Copy ~ => ["Copy","Main",[["Copy","Copy",[["Exec.vt"],~,~,"Main"],~]]]')
    write("Copy/Exec.vt", "Main x => x")
    write("A/First", "Run x => [(*")
    write("A/Last", b"***..*.)]\n;; \0\xff\n")
    inner = '[~,"Copy","Inner.vt",["First","Last"]]'
    outer = '[~,"Copy","Outer.vt",[' + inner + ']]'
    for fragment in (outer, inner + "," + inner, '[~,"Build","Loop.vt",~]'):
        write("A/App.vt", f'Expose ~ => [[{fragment}],~,~,"Run"]')
        if fragment == outer:
            try:
                supply(COMPILER, "Build", root)
            except ValueError as error:
                assert "opt-in" in str(error)
            else:
                raise AssertionError("generator ran without permission")
            build(b"O", ["read A/App.vt", "read A/First", "read A/Last", "read Copy/Exec.vt",
                         "run @/Build/A/Inner.vt", "run @/Build/A/Outer.vt"])
            assert trace.read_bytes().count(b"Run x => [(****..*.)]\n;; \0\xff\n") == 2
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
    paths = ['"../A/Source.vt"']
    try:
        (root / "A/Link.vt").symlink_to("Source.vt")
        (root / "A/Sub").symlink_to(".", target_is_directory=True)
    except OSError as error:
        if getattr(error, "winerror", None) != 1314:
            raise
        print("Windows lacks symlink privilege, testing junction instead")
        subprocess.run(["cmd", "/c", "mklink", "/J", root / "A/Junction", root / "A"], check=True)
        paths.append('[~,"./Junction","Source.vt"]')
    else:
        paths.extend(['"Link.vt"', '[~,"./Sub","Source.vt"]'])
    for path in paths:
        write("A/App.vt", f'Expose ~ => [[{path}],~,~,"Run"]')
        build(None)


def main():
    if not __debug__:
        raise SystemExit("Assertions are required")
    with tempfile.TemporaryDirectory() as directory:
        bindings(Path(directory))
        platforms(Path(directory))
        projections(Path(directory))
        replies(Path(directory))
        projects(Path(directory))
    print("Project bindings, observation order, dependencies, diagnostics and generator requests passed")

"""Exercise ordered service clauses and ordinary reachability in a test binding."""
from pathlib import Path
from tempfile import TemporaryDirectory

from host import COMPILER, SUFFIX, execute, save
from native import run
from runtime import variant


def mixed(root):
    variant.prepare(root)
    path = root / "Process/Binding/Connect.vt"
    variant.replace(path, "Append [rows, rules]", "Append [Clauses rows, rules]")
    with path.open("ab") as output:
        output.write(b"\n" + Path("test/runtime/Clauses.vt").read_bytes())
    compiler = variant.build(root)
    for body, status, expected in (
        ("send 'P'", 0, b"PP"),
        ("Both [input ~, input [~], send]", 0, b"!!ZZ"),
        ("send Missing ~", 1, b""),
        ("input [~, ~]", 0, b""),
        ("Reuse input [~, ~]", 0, b"A"),
        ("Commit [input [~, ~], send]", 0, b"AZZ"),
        ("CommitThenFail input [~, ~]", 1, b"A"),
        ("reverse ['P', 'Q', 'R']", 0, b"RQP"),
    ):
        source = f"""
Platform ~ => Step
Main _ => ~
Step [_, input, send, reverse : _] => {body}
Both [[x], [y], send] => After [send x, send y]
Reuse [one : _] => After [one, one]
Commit [[~, x], send] => send x
CommitThenFail [~ : _] => Missing ~
After [~, next] => next
Missing [_] => ~
""".encode()
        program = save(root / ("mixed" + SUFFIX), execute(compiler, source))
        result = run(program, b"Z")
        assert (result.returncode, result.stdout, result.stderr) == (status, expected, b""), (body, result)
    print("PASS ordered clauses, substituted output, nested calls, sharing, late failure and loop exit")


def unused(root):
    variant.prepare(root)
    path = root / "Process/Binding/Connect.vt"
    # Leave the exact same runtime in both programs. Remove all nine
    # references first, then remove only the unreferenced definitions.
    variant.replace(path, "PairTerm [AtomTerm [entry], NamesOf rows]", "PairTerm [AtomTerm [entry], ~]")
    source = b"\nPlatform ~ => Stop\nStop [_] => ~\nMain _ => ~\n"
    kept = execute(variant.build(root), source)
    variant.replace(path, "Append [rows, rules]", "rules")
    removed = execute(variant.build(root), source)
    assert kept == removed
    assert execute(save(root / ("stop" + SUFFIX), kept), b"X") == b""
    print("PASS nine unused service definitions emit no entries", len(kept))


def identity(root):
    # A shared body may serve two distinct names. Interleaved clauses
    # retain their first match, even when the call precedes both clauses.
    sources = (
        (b"""
Main _ => Both [Left, Right]
Both [f, f] => ['X']
Both [f, g] => [f ~, g ~]
Left _ => 'A'
Right _ => 'A'
""", [(b"", b"AA")]),
        (b"""
Main x => Choose x
Choose ~ => ['E']
Other _ => ['O']
Choose _ => ['N']
""", [(b"", b"E"), (b"Z", b"N")]),
        (b"""Box
Main x => Unbox Box x
Unbox [?Box : xs] => xs
""", [(b"hi", b"hi")]),
    )
    for source, cases in sources:
        program = save(root / ("identity" + SUFFIX), execute(COMPILER, source))
        for data, expected in cases:
            assert execute(program, data) == expected
    print("PASS distinct names, forward references, ordered alternatives and constructors")


def main():
    for test in (identity, mixed, unused):
        with TemporaryDirectory() as tmp:
            test(Path(tmp))

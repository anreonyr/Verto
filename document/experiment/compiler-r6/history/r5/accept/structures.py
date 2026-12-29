"""Verto v2 r3. Test source directly, with one argument tree and no tuple syntax.

python3 accept/structures.py guest release/Verto.elf [--suite tree|bindings|all]

All test sources start with a blank name table. Match inside the program before
serializing. For example, flattening ~ and [~] would erase their difference.
An invalid case only earns a pass if its corresponding valid control works.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

# Each positive case is compiled once, then executed on every supplied input.
positive = {}
negative = {}


def program(name, body, runs, suite="tree"):
    if name in positive or name in negative:
        raise ValueError("duplicate case " + name)
    positive[name] = (suite, "\n" + body.strip() + "\n", runs)


def check_expr(name, expr, pat, answer="Y"):
    program(name, f"""
Main input => Check ({expr})
Check {pat} => ['Y']
Check _ => ['N']
""", [("", answer)])


check_expr("nil", "~", "~")
check_expr("group-nil", "(~)", "~")
check_expr("group-atom", "(('A'))", "('A')")
check_expr("singleton", "['A']", "['A']")
check_expr("nil-in-cell", "[~]", "[~]")
check_expr("nil-not-singleton", "~", "[~]", "N")
check_expr("singleton-not-nil", "[~]", "~", "N")
check_expr("atom-not-singleton", "'A'", "['A']", "N")
check_expr("singleton-not-atom", "['A']", "'A'", "N")
check_expr("nested-singleton", "[[~]]", "[~]", "N")
check_expr("nil-second-field", "['A', ~]", "['A', ~]")
check_expr("two-not-one", "['A', ~]", "['A']", "N")
check_expr("one-not-two", "['A']", "['A', ~]", "N")
check_expr("atom-tail", "['A' : 'B']", "['A' : 'B']")
check_expr("atom-tail-not-spine", "['A' : 'B']", "['A', 'B']", "N")
check_expr("nil-head", "[~ : 'B']", "[~ : 'B']")
check_expr("multi-open", "['A', 'B' : 'C']", "['A', 'B' : 'C']")
check_expr("left-fork", "[['A' : 'B'] : 'C']", "['A', 'B' : 'C']", "N")

program("input-shape", """
Main input => Watch input
Watch ~ => ['E']
Watch [x] => ['S', x]
Watch [x, y] => [y, x]
Watch [x, y : rest] => rest
""", [("", "E"), ("A", "SA"), ("AB", "BA"), ("ABCD", "CD")])

program("application", """
Main input => Read (Build input)
Build input => ['X' : input]
Read ['X' : xs] => xs
""", [("", ""), ("AB", "AB")])

program("tail-call", """
Main input => Inspect ['A' : Rest input]
Rest xs => xs
Inspect [x] => [x]
Inspect [x, y] => [y, x]
Inspect _ => ['Z']
""", [("", "A"), ("B", "BA"), ("BC", "Z")])

program("left-and-right-fork", """
Main input => Inspect [['A' : 'B'], 'C' : 'D']
Inspect [[a : b], c : d] => [d, c, b, a]
""", [("", "DCBA")])

program("multi-tail", """
Main input => Drop ['A', 'B' : input]
Drop [a, b : tail] => tail
""", [("", ""), ("C", "C"), ("CDE", "CDE")])

program("swap", """
Main input => Swap input
Swap [a, b] => [b, a]
Swap _ => ['?']
""", [("AB", "BA"), ("A", "?"), ("ABC", "?"), ("", "?")])

# Flip of [A,B] = Pair([B],A), not the sequence [B,A].
program("flip", """
Main input => Observe (Flip input)
Flip [a : b] => [b : a]
Observe [~, x] => ['!']
Observe [~ : x] => ['S', x]
Observe [[y] : x] => ['P', y, x]
Observe _ => ['?']
""", [("A", "SA"), ("AB", "PBA"), ("ABC", "?")])

program("flip-atom-tail", """
Main input => Observe (Flip ['A' : 'B'])
Flip [a : b] => [b : a]
Observe ['B' : 'A'] => ['Y']
Observe _ => ['N']
""", [("", "Y")])

program("decompose-open", """
Main input => Inspect (Make input)
Make [x, y] => [x : y]
Inspect [x, y] => ['!']
Inspect [x : y] => [y, x]
""", [("AB", "BA"), ("XY", "YX")])

program("single-tree-binding", """
Main input =>
    p <- ['A', 'B']
    Swap p
Swap [a, b] => [b, a]
""", [("", "BA")], "bindings")

program("bind-whole-and-tail", """
Main input =>
    whole :: [x : xs] <- input
    Check [whole, x, xs]
Check [[a : _], b, tail] => [b, a : tail]
""", [("", ""), ("A", "AA"), ("AB", "AAB")], "bindings")

program("bind-nil", """
Main input =>
    x <- ~
    Inspect x
Inspect ~ => ['Y']
Inspect _ => ['N']
""", [("", "Y")], "bindings")

program("tree-equality", """
Main input => Same [['A', ~], ['A']]
Same [x, x] => ['Y']
Same _ => ['N']
""", [("", "N")], "bindings")

program("same-spine", """
Main input => Same [['A', 'B'], ['A' : input]]
Same [x, x] => ['Y']
Same _ => ['N']
""", [("B", "Y"), ("C", "N"), ("", "N")], "bindings")

program("tail-alias", """
Main input => Take input
Take [x : (xs :: ['B'])] => xs
Take _ => ['?']
""", [("AB", "B"), ("AC", "?")], "bindings")

program("input-equals-construction", """
Main input => Compare [input, ['A', 'B']]
Compare [x, x] => ['Y']
Compare _ => ['N']
""", [("", "N"), ("AB", "Y"), ("BA", "N")], "bindings")

program("single-argument-no-wrapper", """
Main input => Show (Identity input)
Identity x => x
Show ~ => ['E']
Show ['A', 'B'] => ['P']
Show _ => ['X']
""",[("", "E"), ("AB", "P"), ("ABC", "X")])

program("flat-binding-chain", """
Main input =>
    [a, b] <- input
    p <- [a : b]
    [x : y] <- p
    [y, x]
""", [("AB", "BA"), ("", ""), ("ACD", "")], "bindings")

program("no-observation-for-binding", """
Main input =>
    unused <- Fault ~
    input
Fault [x] => [x]
""", [("", ""), ("AB", "AB")], "bindings")

program("committed-match", """
Main input => Branch input
Branch [x : xs] =>
    [v] <- xs
    [v]
Branch _ => ['N']
""", [("", "N"), ("A", ""), ("AB", "B"), ("ABC", "")], "bindings")

program("grouped-computed-tail", """
Main input => Read ['A' : (Keep input)]
Keep x => x
Read [x : rest] => rest
""", [("", ""), ("BC", "BC")])

program("multi-line", """
Main xs => [
    'A',
    'B' : xs
]
""", [("", "AB"), ("CD", "ABCD")])


# Controls differ only in the fragment being tested. The expression is actually
# demanded by a structural match. The pattern is the first candidate inspected.
def reject(name, body, control):
    if name in positive or name in negative or control not in positive:
        raise ValueError(name)
    negative[name] = ("\n" + body.strip() + "\n", control)


def expr_source(expr):
    return f"""
Main input => Read {expr}
Read ['A', 'B'] => ['Y']
Read _ => ['N']
"""


def pat_source(pat):
    return f"""
Main input => Read input
Read {pat} => ['Y']
Read _ => ['N']
"""


program("expr-control", expr_source("['A', 'B']"), [("", "Y")])
program("pat-control", pat_source("['A', 'B']"), [("AB", "Y"), ("A", "N")])
for name, bad in [
    ("empty-list", "[]"),
    ("empty-head", "[: 'A']"),
    ("missing-tail", "['A' :]"),
    ("trailing-comma", "['A',]"),
    ("tail-with-comma", "['A' : 'B', 'C']"),
    ("unmatched-delimiter", "['A', 'B')"),
    ("missing-item", "['A', , 'B']"),
    ("empty-group", "()"),
    ("tuple", "('A', 'B')"),
    ("tuple-nil", "('A', ~)"),
    ("old-pair", "('A' : 'B')"),
    ("double-colon-tail", "['A' : 'B' : 'C']"),
    ("empty-tail", "['A' : ~]"),
    ("empty-long-tail", "['A', 'B' : ~]"),
    ("direct-tail", "['A' : ['B']]"),
    ("direct-open-tail", "['A' : ['B' : 'C']]"),
    ("multi-direct-tail", "['A', 'B' : ['C' : 'D']]"),
    ("grouped-nil-tail", "['A' : ((~))]"),
    ("grouped-direct-tail", "['A' : (['B'])]"),
]:
    reject("expr-" + name, expr_source(bad), "expr-control")
    reject("pat-" + name, pat_source(bad), "pat-control")

for name, args in [("old-arguments", "('A', 'B')"), ("old-tuple-arg", "(('A', 'B'))")]:
    reject("call-" + name, expr_source(args).replace("Read " + args, "Read" + args), "expr-control")
    reject("head-" + name, pat_source(args).replace("Read " + args, "Read" + args), "pat-control")


def run(vm, image, data):
    p = subprocess.run([str(vm), str(image)], input=data, capture_output=True, timeout=120)
    if p.returncode not in (0, 1):
        raise RuntimeError(f"VM failure {p.returncode}: {p.stderr[:220]!r}")
    stats = json.loads(p.stderr)
    if stats["status"] != p.returncode or stats["size"] != len(p.stdout):
        raise RuntimeError("inconsistent guest status or byte count")
    return p.returncode, p.stdout, stats.get("marker")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guest", type=Path)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("--suite", choices=["all", "tree", "bindings"], default="all")
    args = parser.parse_args()
    vm, compiler = args.guest.resolve(), args.compiler.resolve()
    selected = {k: v for k, v in positive.items() if args.suite in ("all", v[0])}
    invalid = {k: v for k, v in negative.items() if v[1] in selected}
    passed = set()
    rejected = []
    errors = []
    unchecked = []
    with tempfile.TemporaryDirectory() as folder:
        image = Path(folder) / "program.elf"
        for name, (_, source, runs) in selected.items():
            rc, code, marker = run(vm, compiler, source.encode("ascii"))
            if rc or code[:4] != b"\x7fELF" or code[18:20] != b"\xf3\0":
                errors.append(f"{name}: compilation failed, marker {marker}")
                continue
            image.write_bytes(code)
            for inp, want in runs:
                status, out, marker = run(vm, image, inp.encode("ascii"))
                if status or out != want.encode("ascii"):
                    errors.append(f"{name}: input {inp!r} got {out[:60]!r} / {status}, want {want!r}")
                    break
            else:
                passed.add(name)
        for name, (source, control) in invalid.items():
            rc, out, marker = run(vm, compiler, source.encode("ascii"))
            if rc != 1 or out:
                errors.append(f"{name}: invalid source accepted or emitted output")
            elif control not in passed:
                unchecked.append(f"{name}: rejection inconclusive, control {control} failed")
            else:
                rejected.append(f"{name}={marker}")
    for error in errors + unchecked:
        print(error)
    if rejected:
        print("Rejection markers (also check diagnostic causes): " + " ".join(rejected))
    print(f"{len(passed)}/{len(selected)} valid programs passed, "
          f"{len(rejected)}/{len(invalid)} invalid programs rejected with passing controls, "
          f"{len(errors)} failed, {len(unchecked)} inconclusive")
    return int(bool(errors or unchecked))


if __name__ == "__main__":
    sys.exit(main())

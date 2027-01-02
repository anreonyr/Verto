"""Process boundary test. No external command may participate in a build."""
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import host


def restrict_children():
    if sys.platform == "linux":
        import resource
        # The tester can start the seed. The seed cannot fork, even by absolute path.
        return dict(preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_NPROC, (0, 0)))

    import ctypes as c
    k = c.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = c.c_void_p
    job = c.c_void_p(k.CreateJobObjectW(None, None))
    # JOBOBJECT_BASIC_LIMIT_INFORMATION on Win64. Allow just this test
    # and the one seed under observation in a nested job.
    limits = (c.c_uint32 * 16)()
    limits[4], limits[10] = 8, 2
    if not (job and k.SetInformationJobObject(job, 2, c.byref(limits), c.sizeof(limits))
            and k.AssignProcessToJobObject(job, c.c_void_p(-1))):
        raise c.WinError(c.get_last_error())
    return {}


def protocol(restrictions):
    """Exercise named roots without importing the build driver's protocol."""
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / ("custom" + host.SUFFIX)

        def check(body, expected=b"", status=0, args=(), error=b""):
            source = b"\nPlatform ~ => Step\nMain bytes => bytes\nStep " + body + b"\n"
            host.save(path, host.execute(host.SEED, source))
            result = subprocess.run([path, *args], cwd=tmp, input=b"\0AB", capture_output=True,
                                    timeout=30, **restrictions)
            assert (result.returncode, result.stdout, result.stderr) == (status, expected, error), (body, result)

        for choice in (b"[~, ~]", b"'x'"):
            source = b"\nPlatform ~ => " + choice + b"\nMain bytes => bytes\n"
            assert host.execute(host.SEED, b"\x02" + source).startswith(b"E01 ")
        check(b"[main, get, put : _] => put main get ~", b"\0AB")
        check(b"[_, _, put : _] => [put ['P']]")
        check(b"_ => [['R','x'] : Missing ~]\nMissing [_] => ~", args=("test",))
        after = b"\nAfter [~, next] => next\nMissing [_] => ~"
        step = b"[_, _, put : _] => "
        # A service can travel through an ordinary argument. Invoking it
        # uses the substituted operand and shares the resulting call.
        check(step + b"Send [put, 'P']\nSend [f, x] => f Twice x\nTwice x => [x, x]", b"PP")
        check(step + b"Write [put, ['P', 'Q', 'R'], ~]\nWrite\n"
              b"    [f, ~, acc] => f acc\n    [f, [x : xs], acc] => Write [f, xs, [x : acc]]", b"RQP")
        check(b"[_, get, put : _] => put get Missing ~" + after, b"\0AB")
        check(b"[_, _, put, _, _, _, _, _, _, fail] => [fail ~, put ['!']]")
        check(b"[_, _, put, _, _, _, _, _, _, fail] => After [put ['!'], fail ~]" + after, b"!", 1)
        check(step + b"After [put ['A'], put ['B']]" + after, b"AB")
        check(step + b"Twice [put ['Q']]\nTwice [x] => After [x, x]" + after, b"Q")
        # Matching can force a service before the candidate misses.
        # Retry shares its result. Failure in a selected body never retries.
        attempt = step + b'Check [put "A", put]\n'
        fallback = b'Check [~, p] => p "B"'
        check(attempt + b"Check [[_], _] => ~\n" + fallback, b"AB")
        check(attempt + b"Check [~, _] => Missing ~\n" + fallback + after, b"A", 1)
        # Neither an equality test nor one shared rule body merges calls.
        check(step + b'Equal [put "Q", put "Q"]\nEqual [x, x] => ~', b"QQ")
        check(step + b'After [Send put, Send put]\nSend p => p "Q"' + after, b"QQ")
        # A projection is a suspended subject, including inside another
        # Form. The first call is needed only if the inner value is tested.
        nested = step + b'Probe [Cell { ~ [put "A"] }, put]\n'
        check(nested + b'Probe [#[#x], p] => p "B"', b"B")
        check(nested + b'Probe [#[#~], p] => p "B"', b"AB")
        # A failed outer validation cannot withdraw the nested write.
        check(step + b"put ['A' : After [put ['B'], Missing ~]]" + after, b"B", 1)
        check(step + b"put ['A' : After [put ['B'], ['C']]]" + after, b"BAC")
        check(step + b"put ['A' : Missing ~]" + after, status=1)
        check(step + b"After [put ['A'], Missing ~]" + after, b"A", 1)
        # Request only the first leaf. A plain Form must finish the walk,
        # whereas a stored Form preserves the suspended Site and suffix.
        first = b"\nFirst [~ : _] => ~\nFirst [. : _] => ~"
        check(step + b"First (# [., *, put ['A'], put ['B']])" + first, b"AB")
        check(step + b"First (# (Cell { (put ['S']) [put ['A'], put ['B']] }))" + first, b"A")
        check(step + b"First (# [., *, put ['A'], Missing ~, put ['B']])" + first + after, b"A", 1)
        # Neither the constructor nor an edit group schedules its fields.
        # Only the consumer chooses the order. Reusing an old field shares it.
        box = b"""
@Box [a,b]
    Deliver => After [a,b]
    Back => After [b,a]
    First => a
    Replace send => $ { b => send "B", a => send "A" }
    Swap => $ { b => a, a => b }
    Copy => $ { b => a }
"""
        receiver = step + b'Box { b => put "Y", a => put "X" } -> '
        for call, output in [(b'Deliver', b'XY'), (b'Swap -> Deliver', b'YX'),
                             (b'Copy -> Deliver', b'X'), (b'Replace put -> First', b'A'),
                             (b'Replace put -> Deliver', b'AB'), (b'Replace put -> Back', b'BA')]:
            check(receiver + call + box + after, output)
        fields = b"[_, _, put, _, _, read, publish, run, log, _] => "
        args = ("test",)
        check(fields + b"log ['K']", args=args, error=b"K\n")
        check(fields + b"After [put ['K'], log ~]" + after, b"K", args=args, error=b"\n")
        check(fields + b"log ['A' : After [log ['B'], ['C']]]" + after, args=args, error=b"B\nAC\n")
        check(fields + b"log ['A' : After [log ['B'], Missing ~]]" + after, status=1,
              args=args, error=b"B\n")
        check(fields + b"[read ['z'], publish [['z'], ['x']], run [~, ~], log ['x']]", args=args)
        assert not (Path(tmp) / "z").exists()
        data = bytes(range(256)) * 2048
        (Path(tmp) / "i").write_bytes(data)
        dest = Path(tmp) / "o"
        check(fields + b"publish [['o'], ['*' : read ['i']]]", args=args)
        assert dest.read_bytes() == b"*" + data
        check(fields + b"publish [['o'], ['x' : Missing ~]]" + after, args=args, status=1)
        check(fields + b"publish [['o', (........), 'x'], ['x']]", args=args, status=1)
        assert dest.read_bytes() == b"*" + data
        check(fields + b"put read ['o']", b"*" + data, args=args)
        (Path(tmp) / "p").write_bytes(host.execute(host.SEED, b"\nMain x => x\n"))
        check(fields + b"put run [read ['p'], read ['i']]", data, args=args)
        check(fields + b"run [After [log ['P'], ~], After [log ['I'], Missing ~]]" + after,
              args=args, status=1, error=b"I\n")
    print("PASS named roots, ordinary return trees, sharing and service observation order")


def exchange(restrictions, remap=False):
    source = Path("test/runtime/Exchange.vt").read_bytes()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree("Process", root / "Process")
        (root / "Client").mkdir()
        (root / "Client/Main.vt").write_bytes(source)
        if remap:
            # Change only the client and its imported adapter, keeping the seed fixed.
            for path in (root / "Client/Main.vt", root / "Process/Adapter.vt"):
                body = path.read_bytes()
                for tag, replacement in zip("RPLDESX", "2345678"):
                    body = body.replace(f"['{tag}'".encode(), f"['{replacement}'".encode())
                path.write_bytes(body)
        (root / "Build.vt").write_bytes(b"""
Exercise ~ => ["Client", "Main", [
    ["Client", "Client", [["Main.vt"], ~, [
        [[~, "/Process", ["Project.vt", "Main"]], "Run"]
    ], "Main"], ~]
]]
""")
        program = host.save(root / ("exchange" + host.SUFFIX),
                            host.project(host.SEED, "Exercise", root)[0])

        def call(arg, expect=0):
            result = subprocess.run([program, arg], cwd=root, capture_output=True,
                                    env=dict(os.environ, PATH=""), timeout=30, **restrictions)
            assert result.returncode == expect and not result.stdout, (arg, result)
            return result.stderr

        assert host.execute(program, b"data") == b"data"
        data = bytes(range(256)) * 256
        (root / "a").write_bytes(data)
        (root / "b").write_bytes(b"!" * 524288)
        call("r")
        assert (root / "o").read_bytes() == b"!" + data
        assert call("t", 1) == b"T\n"  # Log first, then observe the failing continuation.
        assert call("d") == b"D\n"  # A terminal message never needs its continuation.
        call("f", 1)
        call("s", 1)
        assert (root / "o").read_bytes() == b"!" + data
        call("n", 1)
        call("./a", 1)
        call("a")
        if host.HOST == host.LINUX:
            (root / "link").symlink_to("a")
            call("link", 1)
        else:
            call("NUL", 1)
            call("a:stream", 1)
        print("PASS closure retained across collection, late failure, path checks",
              "with remapped operations" if remap else "with original operations")


def main():
    assert list(Path("tool").glob("seed-*")) == [host.SEED.relative_to(host.ROOT)]
    restrictions = restrict_children()
    protocol(restrictions)
    exchange(restrictions)
    exchange(restrictions, remap=True)

    def run(*args):
        subprocess.run([host.SEED, *args], check=True, timeout=930,
                       env=dict(os.environ, PATH=""), **restrictions)

    run("--target", "RV64I", "--goal", "Reverse")
    assert not host.COMPILER.exists()
    assert (host.OUT / "RV64I/Reverse.elf").read_bytes().startswith(b"\x7fELF")
    run("--reproduce")
    assert not host.COMPILER.exists()
    run("--verify", "--goal", "Reverse")
    assert host.SEED.read_bytes() == host.COMPILER.read_bytes()
    example = host.OUT / host.HOST / ("Reverse" + host.SUFFIX)
    assert host.execute(example, b"\0\xffA") == b"A\xff\0"
    print("PASS native build, reproduction, bootstrap and Reverse with empty PATH and child limits")


if __name__ == "__main__":
    main()

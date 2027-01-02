"""Measure actual native slot claims, collections, sharing and exhaustion."""
from pathlib import Path
from tempfile import TemporaryDirectory

from native import COMPILER, SUFFIX, run, save, metrics
from runtime import variant
from host import execute, project, HOST


def check(root, drivers, source):
    normal, probe = [save(root / (str(i) + SUFFIX), execute(driver, source))
                     for i, driver in enumerate(drivers)]

    def observe(data, expected):
        plain = run(normal, data)
        seen = run(probe, data)
        for p in (plain, seen):
            assert (p.returncode, p.stdout) == (int(expected is None), expected or b""), p
        return metrics(seen)
    return observe


def sharing(root):
    source = Path("test/runtime/Sharing.vt").read_bytes()
    observe = check(root, (COMPILER, variant.TRACER), source)
    stats = observe(bytes(range(256)) * 256, b"LRLR")
    assert stats[12:15] == (65536, 2, 2), stats
    slot, published, head, tail, again, left, right = stats[15:22]
    assert stats[22] == 0, "tracked slot reclaimed"
    assert slot >= 0x4000000 and published < again and head and tail, stats
    assert (head, tail) == (left, right), stats
    print("PASS shared result retained across collection", published, again)


def limited(root):
    compiler = variant.compiler(root, "Compiler/Target/System/Quota.vt", b"""InitialRegion ~ => [(......*.),(........),(........),(........),(........),(........),(........),(........)]
MaximumRegion ~ => [(........),(..*.....),(........),(........),(........),(........),(........),(........)]
""")
    variant.instrument(root)
    traced = save(root / ("bounded" + SUFFIX), project(COMPILER, HOST, root)[0])
    echo = check(root, (compiler, traced), b"\nMain input => input\n")
    assert echo(b"", b"")[5:7] == (0, 0)
    full = echo(bytes(range(32)), bytes(range(32)))
    exhausted = echo(bytes(range(33)), None)
    for stats in (full, exhausted):
        fresh, reused, released, collections, survivors, growth, failures = stats[5:12]
        assert stats[23] - 0x4000000 == 1024, stats
        assert fresh == 32 and reused == released == 0, stats
        assert survivors and collections == growth, stats
    assert exhausted[8] == full[8] + 1 and full[11] == 0 and exhausted[11] == 1
    walk = check(root, (compiler, traced), Path("test/runtime/Walk.vt").read_bytes())
    for length in (8, 20):
        stats = walk(b"x" * length, b"OK")
        assert stats[5] <= 32 and stats[6] and stats[7], stats
    print("PASS heap growth, live roots, reuse and exhaustion")


def main():
    with TemporaryDirectory() as directory:
        sharing(Path(directory))
        limited(Path(directory))

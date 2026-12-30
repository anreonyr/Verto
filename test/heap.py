"""Observe a published result across collection and exhaust a bounded heap."""
import csv
import json
from pathlib import Path
import subprocess
import tempfile

from runtime import variant


def program(root, compiler, source):
    image = root / "program.elf"
    result = subprocess.run(["build/run", compiler], input=source, capture_output=True,
                            timeout=60, check=True)
    image.write_bytes(result.stdout)
    return image


def observe(image, data, expected, audit=False):
    root = image.parent
    report = root / "metrics"
    env = {"VERTO_REPORT": str(report)}
    if audit:
        env["VERTO_AUDIT"] = str(root / "events")
    child = subprocess.run(["build/observe", image], input=data, capture_output=True,
                           env=env, timeout=60)
    if (child.returncode, child.stdout) != (int(expected is None), expected or b""):
        raise ValueError(child.returncode, child.stdout[:32], child.stderr[:256])
    return json.loads(report.read_bytes())


def sharing(root):
    source = Path("test/runtime/Sharing.vt").read_bytes()
    image = program(root, "build/Verto.elf", source)
    stats = observe(image, bytes(range(256)) * 256, b"LRLR", audit=True)
    assert stats["published"] == 2 and stats["generations_read_after_gc"] >= 1
    with (root / "events").open() as stream:
        reads = [row for row in csv.DictReader(stream)
                 if row["event"] in ("force", "published", "reobserve")]
    first, published, other, _, again = reads
    assert [r["event"] for r in reads] == ["force", "published", "force", "published", "reobserve"]
    assert first["generation"] != other["generation"]
    assert first["generation"] == published["generation"] == again["generation"]
    assert int(published["collection"]) < int(again["collection"])
    assert all(published[k] == again[k] for k in ("slot", "head", "tail"))
    print("PASS shared result retained across collection")


def limited(root):
    # Two slots initially, at most 32. Force growth, then refuse a 33rd live slot.
    compiler = variant.compiler(root, "Compiler/Target/System/Quota.vt", b"""InitialRegion ~ => [64,0,0,0,0,0,0,0]
MaximumRegion ~ => [0,4,0,0,0,0,0,0]
""")
    echo = program(root, compiler, b"\nMain input => input\n")
    assert observe(echo, b"", b"")["claims"] == 0
    full = observe(echo, bytes(range(32)), bytes(range(32)))
    exhausted = observe(echo, bytes(range(33)), None)
    for result in (full, exhausted):
        assert result["live"] == result["fresh"] == 32 and result["heap"] == 1024
        assert result["reused"] == result["released"] == 0
        assert result["survivors"] and result["collections"] == result["events"]["GrowRegion"]["visits"]
    assert exhausted["collections"] == full["collections"] + 1
    assert full["events"]["AllocationFailure"]["visits"] == 0
    assert exhausted["events"]["AllocationFailure"]["visits"] == 1
    walk = program(root, compiler, Path("test/runtime/Walk.vt").read_bytes())
    for length in (8, 20):
        stats = observe(walk, b"x" * length, b"OK")
        assert stats["released"] and stats["reused"] and stats["heap"] <= 1024
    print("PASS heap growth, live roots, reuse and exhaustion")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions are required")
    with tempfile.TemporaryDirectory() as directory:
        sharing(Path(directory))
        limited(Path(directory))

"""Compare real native transfers with scripted caps and failure completions."""
import os
from pathlib import Path
import struct
import subprocess
import tempfile

from native import run
from runtime import variant
from tool.bootstrap import COMPILER, HOST, LINUX, SUFFIX, execute, save


CASES = [
    # name, input, read completions, write completions, exit status, committed bytes
    ('empty', b'', [], [], 0, b''),
    ('binary', bytes(range(256)), [], [], 0, bytes(range(256))),
    ('retry', b'A\0B\xffCD', [-4, -4, 1, -4], [-4, 1, -4], 0, b'A\0B\xffCD'),
    ('eof', b'WXYZ', [1, 1, -2], [], 0, b'WX'),
    ('read-error', b'INPUT', [1, 1, -1], [], 1, b''),
    ('write-error', b'OUTPUT', [], [1, -4, 1, -1], 1, b'OU'),
    ('zero-write', b'OUTPUT', [], [1, -2], 1, b'O'),
    ('late-failure', b'Foo', [], [], 1, b''),
    ('other-branch', b'Bar', [], [], 0, b'P'),
    ('short', bytes(range(23)), [-4, 2, 7, 3, 19, 6], [3, -4, 2, 9, 4, 5, 1, 3], 0, bytes(range(23))),
    ('partial-error', b'abcdefghijkl', [6, 8], [4, 2, -1], 1, b'abcdef'),
    ('early-eof', b'0123456789', [4, 2, -2], [2, 5], 0, b'012345'),
]


def completions(kind, grants, remaining):
    script = iter(grants)
    offset = 0
    while kind == 'Read' or remaining:
        offered = 8 if kind == 'Read' else min(8 - offset, remaining)
        cap = next(script, 1)
        actual = 0 if cap == -2 else min(cap, offered, remaining)
        yield kind, 0x02000000 + offset * 8, offered, actual
        if actual == -4:
            continue
        if actual <= 0:
            return
        remaining -= actual
        if kind == 'Write':
            offset = (offset + actual) % 8


def buffered(root):
    variant.prepare(root)
    base = root / "Compiler/Target"
    folder = base / "Memory"
    folder.mkdir()
    native = base / variant.SYSTEM
    platform = native.name
    descriptor = (native / "Project.vt").read_text()
    for name in ("Memory.vt", "Process.vt", "State.vt"):
        descriptor = descriptor.replace(f'"{name}"', f'[~, "/Compiler/Target/{variant.SYSTEM}", "{name}"]')
    descriptor = descriptor.replace('"Stream.vt"', '"Stream.vt", "Bytes.vt", "Script.vt"')
    if HOST != LINUX:
        descriptor = descriptor.replace("CompareByte CompareQ", "CompareByte CompareDword CompareQ")
    descriptor = descriptor.replace('"AddByte ', '"Loaded Again DefaultCap Grant Positive Ready AddByte ')
    (folder / "Project.vt").write_bytes(descriptor.encode())
    tests = Path("test/runtime/Memory")
    (folder / "Bytes.vt").write_bytes((tests / "Bytes.vt").read_bytes())
    (folder / "Script.vt").write_bytes((tests / (platform + ".vt")).read_bytes())
    stream = (native / "Stream.vt").read_text().replace("ServiceWidth ~ => 128", "ServiceWidth ~ => 8")
    stream = stream.replace("ReadInput [ok, denied]\n    [?OutputChunk",
                            "Append [Script ~, Window [1, 0, 16, ReadInput, ok, denied]]\n    [?OutputChunk")
    stream = stream.replace("=> WriteOutput [ok, denied]", "=> Window [2, 8, 24, WriteOutput, ok, denied]")
    stream = stream.replace(f"=> Stop{platform} Branch [succeeded, 0, 1]",
                            f"=> Append [Report ~, Stop{platform} Branch [succeeded, 0, 1]]")
    count = "Rdx" if HOST == LINUX else "R8"
    stream = stream.replace(f"ReadRole [{count}, Offered]", f"[LoadQ [{count}, Control 48]]")
    (folder / "Stream.vt").write_bytes(stream.encode())
    variant.replace(root / "Build.vt", f'"{variant.SYSTEM}"', '"Memory"')
    return variant.build(root)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = b"\nMain bytes => bytes\n"
        normal = save(root / ("echo" + SUFFIX), execute(COMPILER, source))
        data = bytes(range(256)) * 129
        assert execute(normal, data) == data
        # Both kernels must reject output to a pipe with no reader.
        reader, writer = os.pipe()
        os.close(reader)
        with os.fdopen(writer, "wb") as broken:
            assert subprocess.run([normal], input=data, stdout=broken, timeout=15).returncode == 1
        if HOST == LINUX:
            with open("/dev/full", "wb") as full:
                assert subprocess.run([normal], input=data, stdout=full, timeout=15).returncode == 1
        compiler = buffered(root)
        images = [save(root / (str(i) + SUFFIX), execute(compiler, src))
                  for i, src in enumerate((source, Path("test/runtime/LateFailure.vt").read_bytes()))]
        for name, data, reads, writes, status, expected in CASES:
            script = b"".join(bytes(n & 255 for n in steps).ljust(8, b"\0") for steps in (reads, writes))
            special = name in ("late-failure", "other-branch")
            child = run(images[special], script + data)
            assert (child.returncode, child.stdout) == (status, expected), (name, child.returncode, child.stdout)
            requests = list(completions("Read", reads, len(data)))
            consumed = sum(max(0, item[-1]) for item in requests)
            produced = len(expected) if special else consumed if requests[-1][-1] == 0 else 0
            trace = requests + list(completions("Write", writes, produced))
            assert struct.unpack_from("<3Q", child.stderr, 16) == (len(reads), len(writes), 4 * len(trace)), name
            actual = list(struct.iter_unpack("<BBBb", child.stderr[64:]))
            wanted = [(1 if k == "Read" else 2, cursor & 255, offer, result)
                      for k, cursor, offer, result in trace]
            assert actual == wanted, (name, actual[:16], wanted[:16])
    if HOST != LINUX:
        from x64 import faults
        faults.verify()
    print("PASS native streams, broken pipe and", len(CASES), "scripted transfers")


if __name__ == "__main__":
    main()

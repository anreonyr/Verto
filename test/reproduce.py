"""Rebuild the compiler in an empty directory with an independent packet driver."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile


def frame(data):
    return str(len(data)).encode() + b":" + data + b","


def reproduce(folder):
    # Compile the interpreter independently. No supply, Makefiles, transcripts
    # or intermediate modules are available to the compiling guest.
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run([*cc, "-O2", "-std=gnu11", "tool/Guest.c", "-o", folder / "run"],
                   check=True, timeout=120)
    compiler = Path("build/Verto.elf").read_bytes()
    (folder / "compiler").write_bytes(compiler)
    script = Path("Build.vt").read_bytes()
    inputs = {p.as_posix().encode(): p.read_bytes()
              for root in ("Compiler", "Sequence") for p in Path(root).rglob("*.vt")}

    def execute(image, data):
        p = subprocess.run(["./run", image], cwd=folder, env={}, input=data,
                           capture_output=True, timeout=720)
        if p.returncode:
            raise RuntimeError(image, p.stderr[:512])
        stats = json.loads(p.stderr)
        assert not stats["status"] and stats["size"] == len(p.stdout)
        return p.stdout

    packet = b"\x01" + frame(b"Compiler") + frame(script)
    batches = []
    while True:
        answer = execute("compiler", packet)
        if answer.startswith(b"\x00\x7fELF"):
            image = answer[1:]
            break
        assert answer.startswith(b"\x01") and answer.endswith(b"\x00"), answer[:100]
        keys = answer[1:-1].split(b"\x00")
        batches.append(keys)
        for key in keys:
            assert key in inputs, ("duplicate or unknown source", key)
            packet += frame(key) + frame(inputs.pop(key))

    # Only the other target implementations may be absent from this build.
    optional = tuple(b"Compiler/Target/" + name + b"/" for name in
                     (b"ABI/X64", b"ISA/X64", b"Image/ELF", b"Image/PE",
                      b"System/Linux", b"System/Windows"))
    assert all(key.startswith(optional) for key in inputs), sorted(inputs)
    assert not any(key.startswith(optional) for batch in batches for key in batch)
    assert batches[:3] == [
        [b"Compiler/Project.vt"],
        [b"Sequence/Project.vt", b"Compiler/Target/ISA/RV64I/Project.vt"],
        [b"Compiler/Target/ABI/Project.vt", b"Compiler/Target/Image/Project.vt",
         b"Compiler/Target/System/Project.vt"],
    ]
    assert packet == Path("build/Verto.in").read_bytes()
    assert image == compiler
    (folder / "rebuilt").write_bytes(image)
    program = execute("rebuilt", b"\nMain [a, b] => [b, a]\n")
    assert program.startswith(b"\x7fELF") and program != image
    (folder / "swap").write_bytes(program)
    assert execute("swap", b"AB") == b"BA"
    print("Independent rebuild passed", list(map(len, batches)), hashlib.sha256(image).hexdigest())


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions are required")
    with tempfile.TemporaryDirectory() as path:
        reproduce(Path(path))

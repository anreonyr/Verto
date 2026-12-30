"""Repeat project discovery independently with only the rebuilt compiler."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from native import MAGIC, SUFFIX
from tool.bootstrap import HOST, WINDOWS


def frame(data):
    return str(len(data)).encode() + b":" + data + b","


def reproduce(first):
    compiler, transcript = first
    inputs = {p.as_posix().encode(): p.read_bytes() for root in ("Compiler", "Sequence")
              for p in Path(root).rglob("*.vt")}
    with TemporaryDirectory() as tmp:
        def install(name, body):
            image = Path(tmp) / (name + SUFFIX)
            image.write_bytes(body)
            image.chmod(0o755)
            return image

        def execute(image, data):
            return subprocess.run([image], cwd=tmp, input=data, capture_output=True,
                                  check=True, timeout=720).stdout

        driver = install("compiler", compiler)
        packet = b"\x01" + frame(HOST.encode()) + frame(Path("Build.vt").read_bytes())
        batches = []
        while True:
            answer = execute(driver, packet)
            if answer.startswith(b"\0" + MAGIC):
                assert answer[1:] == compiler
                break
            assert answer[:1] == b"\1" and answer[-1:] == b"\0", answer[:100]
            keys = answer[1:-1].split(b"\0")
            batches.append(keys)
            for key in keys:
                assert key in inputs, ("duplicate or unknown source", key)
                packet += frame(key) + frame(inputs.pop(key))
        system, fmt = (b"Windows", b"PE") if HOST == WINDOWS else (b"Linux", b"ELF")
        assert batches[:3] == [
            [b"Compiler/Project.vt"],
            [b"Sequence/Project.vt", b"Compiler/Target/ISA/X64/Project.vt"],
            [b"Compiler/Target/ABI/X64/Project.vt", b"Compiler/Target/Image/" + fmt + b"/Project.vt",
             b"Compiler/Target/System/" + system + b"/Project.vt"],
        ]
        assert packet == transcript
        program = execute(install("rebuilt", answer[1:]), b"\nMain [a, b] => [b, a]\n")
        assert program.startswith(MAGIC) and program != compiler
        assert execute(install("swap", program), b"AB") == b"BA"
    print("PASS independent rebuild", list(map(len, batches)), sha256(compiler).hexdigest())

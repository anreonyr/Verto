"""Replay a compiler's ordinary project input on its RV64I cross compiler."""
from pathlib import Path
import subprocess
import sys


def native(compiler, output):
    with compiler.with_suffix(".in").open("rb") as packet:
        answer = subprocess.run(["build/run", compiler], stdin=packet,
                                stdout=subprocess.PIPE, check=True).stdout
    signature = b"MZ" if output.suffix == ".exe" else b"\x7fELF\x02\x01"
    if not answer.startswith(b"\0" + signature):
        raise ValueError("expected a complete project image", answer[:12])
    temporary = output.with_name(output.name + ".tmp")
    temporary.write_bytes(answer[1:])
    temporary.chmod(0o755)
    temporary.replace(output)


if __name__ == "__main__":
    native(Path(sys.argv[1]), Path(sys.argv[2]))

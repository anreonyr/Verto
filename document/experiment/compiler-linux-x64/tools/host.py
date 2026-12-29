"""Execute a Linux ELF directly with binary input and output."""
from pathlib import Path
import subprocess
import tempfile


def run(exe, data, *, pipe=False, timeout=120):
    cmd = [str(Path(exe).resolve(strict=True))]
    if pipe:
        process = subprocess.run(cmd, input=data, capture_output=True, timeout=timeout)
        output = process.stdout
    else:
        with tempfile.TemporaryFile() as src, tempfile.TemporaryFile() as dst:
            src.write(data)
            src.seek(0)
            process = subprocess.run(cmd, stdin=src, stdout=dst, stderr=subprocess.PIPE, timeout=timeout)
            dst.seek(0)
            output = dst.read()
    if process.returncode < 0 or process.stderr:
        raise RuntimeError(f"{exe} returned {process.returncode}: {process.stderr[:240]!r}")
    return process.returncode, output

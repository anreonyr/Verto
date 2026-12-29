"""Launch a generated PE with byte streams, on Windows or through Wine."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def launcher():
    if os.name == "nt":
        return []
    wine = os.environ.get("WINE") or shutil.which("wine64") or shutil.which("wine")
    if not wine:
        raise OSError("Set WINE to the Wine executable, or run on Windows")
    return [wine]


def run(exe, data, *, pipe=False, timeout=120):
    cmd = [*launcher(), str(Path(exe).resolve(strict=True))]
    # Avoid console conversion and prevent service processes from keeping
    # captured pipes open. Explicitly exercise anonymous pipes on request.
    with tempfile.TemporaryFile() as err, tempfile.TemporaryFile() as src, tempfile.TemporaryFile() as dst:
        if pipe:
            process = subprocess.run(cmd, input=data, stdout=subprocess.PIPE, stderr=err, timeout=timeout)
            output = process.stdout
        else:
            src.write(data)
            src.seek(0)
            process = subprocess.run(cmd, stdin=src, stdout=dst, stderr=err, timeout=timeout)
            dst.seek(0)
            output = dst.read()
        err.seek(0)
        if process.returncode not in range(256):
            raise RuntimeError(f"{exe} exited with {process.returncode:#x}: {err.read(512)!r}")
        return process.returncode, output

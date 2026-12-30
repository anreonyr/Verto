"""Run each example and verify its declared input paths."""
from pathlib import Path
import subprocess


def check(goal, data, output, status=0):
    image = Path("build", goal + ".elf")
    proc = subprocess.run(["build/run", image], input=data, capture_output=True, timeout=60)
    if (proc.returncode, proc.stdout) != (status, output):
        raise AssertionError((goal, data[:20], proc.stdout[:20], proc.stderr))
    subprocess.run(["build/supply", "--check", ".", "Build.vt", goal, image.with_suffix(".in")],
                   check=True)


check("Reverse", b"", b"")
check("Reverse", bytes(range(256)), bytes(reversed(range(256))))
check("Position", b"AAB", b"BA")
check("Position", b"ACB", b"", 1)
print("Examples passed")

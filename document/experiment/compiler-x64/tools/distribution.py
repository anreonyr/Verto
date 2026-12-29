"""Select common source files and write deterministic checksum lists."""
from hashlib import sha256
from pathlib import Path

SHARED = Path(__file__).resolve().parents[1]
R6 = SHARED.parent / "compiler-r6"


def include(folder, files, patterns):
    for pattern in patterns:
        entries = sorted(folder.glob(pattern))
        if not entries:
            raise FileNotFoundError(folder / pattern)
        for path in entries:
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"expected a regular file: {path}")
            key = path.relative_to(folder).as_posix()
            raw = path.read_bytes()
            if key.endswith(".cmd"):
                raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            files[key] = raw


def add_dependencies(files):
    r6 = {}
    include(R6, r6, [
        "src/Modules", "src/**/*.vt", "release/Verto.elf", "release/Verto.vt",
        "tools/Guest.c", "tools/Observe.h", "tools/Buffer.h", "tools/Publish.vt",
        "tools/common.py", "tools/variants.py", "tools/meter.py", "tools/trajectory.py", "tools/modules.py",
        "tests/runtime/FreeList.vt", "history/r5/examples/**/*.vt", "history/r5/targets/*.vt",
        "history/r5/targets/*.json", "history/r5/targets/maze.txt", "history/r5/work/tests/*.vt",
        "history/r5/work/tests/*.json", "history/r5/accept/machine_cases.py", "history/r5/accept/example.json",
        "history/r5/tools/rvstate.py", "history/r5/tests/trees.py", "history/r5/tests/mixed.py",
        "history/r5/tests/frontend.py", "history/r5/tests/state_cases.py", "history/r5/tests/machine.py",
    ])
    common = {}
    include(SHARED, common, ["README.md", "src/**/*.vt", "tools/cross.mk", "tools/publish.sh", "tools/*.py", "tests/*.py"])
    files.update({"compiler-x64/" + key: data for key, data in common.items()})
    files.update({"compiler-r6/" + key: data for key, data in r6.items()})


def manifest(files):
    return "".join(f"{sha256(data).hexdigest()}  {key}\n" for key, data in sorted(files.items())).encode()


def verify_release(root):
    for entry in (root / "release/SHA256SUMS").read_text().splitlines():
        expected, name = entry.split(maxsplit=1)
        if sha256((root / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"release hash mismatch: {name}")

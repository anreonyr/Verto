#!/usr/bin/env python3
"""Rebuild the Windows compiler from the repository modules with a Windows seed."""
import argparse
import hashlib
from pathlib import Path, PurePosixPath

from host import run

ROOT = Path(__file__).resolve().parents[1]
R6 = ROOT.parent / "compiler-r6"


def module_archive():
    result = bytearray()
    seen = set()
    for key in (ROOT / "src/Modules").read_text(encoding="ascii").splitlines():
        path = PurePosixPath(key)
        if (path.suffix != ".vt" or key != str(path) or path.is_absolute() or ".." in path.parts
                or "\\" in key or ":" in key or key in seen):
            raise ValueError(f"invalid module key {key!r}")
        seen.add(key)
        if path.parts[0] == "r6":
            file = R6 / "src" / path.relative_to("r6")
        else:
            file = ROOT / "src" / path
            shared = ROOT.parent / "compiler-x64/src" / path
            if shared.is_file():
                if file.is_file():
                    raise ValueError(f"duplicate module {key}")
                file = shared
        data = file.read_bytes()
        if b"\0" in data or not data.endswith(b"\n") or b"\r" in data:
            raise ValueError(f"expected LF-terminated Verto source in {file}")
        result.extend(key.encode("ascii") + b"\0" + data + b"\0")
    return bytes(result)


def create(program, data, target):
    status, output = run(program, data)
    if status or not output or (target.suffix == ".exe" and not output.startswith(b"MZ")):
        raise RuntimeError(f"{program.name} could not generate {target.name} (status {status})")
    target.write_bytes(output)
    return target


def rebuild(seed, folder, *, check=False):
    folder.mkdir(exist_ok=True, parents=True)
    if seed.resolve() in [(folder / n).resolve() for n in ("Publish.exe", "G1.exe", "G2.exe", "G3.exe")]:
        raise ValueError("keep the seed outside the output files")
    publisher = create(seed, (R6 / "tools/Publish.vt").read_bytes(), folder / "Publish.exe")
    source = create(publisher, module_archive(), folder / "Verto.vt").read_bytes()
    g1 = create(seed, source, folder / "G1.exe")
    g2 = create(g1, source, folder / "G2.exe")
    g3 = create(g2, source, folder / "G3.exe")
    if g2.read_bytes() != g3.read_bytes():
        raise RuntimeError("G2 and G3 differ")
    if check and not (seed.read_bytes() == g1.read_bytes() == g2.read_bytes()):
        raise RuntimeError("the seed differs from the reconstructed compiler")
    return g3


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=Path, default=ROOT / "release/Verto.exe")
    parser.add_argument("--out", type=Path, default=ROOT / "build/native")
    parser.add_argument("--check", action="store_true", help="also require seed = G1 = G2")
    args = parser.parse_args()
    compiler = rebuild(args.seed, args.out, check=args.check)
    print(hashlib.sha256(compiler.read_bytes()).hexdigest(), compiler)

"""Build a temporary compiler target with the regular project driver."""
import shutil
import subprocess


def prepare(root):
    shutil.copy("Build.vt", root)
    for folder in ("Compiler", "Sequence"):
        shutil.copytree(folder, root / folder)


def compiler(root, file, body):
    prepare(root)
    target = root / file
    if not target.is_file():
        raise ValueError("missing target", target)
    target.write_bytes(body)
    return build(root, "Compiler")


def build(root, goal):
    result = subprocess.run(["build/supply", "build/Verto.elf", root, "Build.vt", goal,
                             root / "self.in"], capture_output=True, timeout=720)
    if result.returncode or not result.stdout.startswith(b"\x7fELF"):
        raise ValueError("compiler build", goal, result.stderr.decode())
    image = root / "compiler.elf"
    image.write_bytes(result.stdout)
    return image

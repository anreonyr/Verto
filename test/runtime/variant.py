"""Build a temporary compiler target with the regular project driver."""
import shutil
import subprocess


def compiler(root, file, body, extra_names=""):
    shutil.copy("Build.vt", root)
    for folder in ("Compiler", "Sequence"):
        shutil.copytree(folder, root / folder)
    target = root / "Compiler/Target/System" / file
    if not target.is_file():
        raise ValueError("missing target", target)
    target.write_bytes(body)
    if extra_names:
        project = root / "Compiler/Project.vt"
        symbols = "Symbols ~ => Words ["
        text = project.read_text()
        if text.count(symbols) != 1:
            raise ValueError("expected one compiler symbol declaration")
        project.write_text(text.replace(symbols, symbols + f'\n    "{extra_names}",'))
    result = subprocess.run(["build/supply", "build/Verto.elf", root, "Build.vt", "Compiler",
                             root / "self.in"], capture_output=True, timeout=720)
    if result.returncode or not result.stdout.startswith(b"\x7fELF"):
        raise ValueError("compiler build", file, result.stderr.decode())
    image = root / "compiler.elf"
    image.write_bytes(result.stdout)
    return image

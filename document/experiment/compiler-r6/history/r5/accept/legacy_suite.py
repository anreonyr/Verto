"""Run unchanged historical assertions in a scratch copy using the explicit v1 entry."""
from pathlib import Path
import subprocess, sys, tempfile, shutil

root = Path(__file__).resolve().parents[1]
vm, compiler = [Path(p).resolve() for p in sys.argv[1:]]
with tempfile.TemporaryDirectory() as temp:
    base = Path(temp)
    here = base / 'work'
    here.mkdir()
    (base / 'baseline').symlink_to(root / 'baseline', target_is_directory=True)
    (here / 'guest').symlink_to(vm)
    (here / 'Verto.elf').symlink_to(compiler)
    (here / 'tests').symlink_to(root / 'work/tests', target_is_directory=True)
    shutil.copyfile(root / 'work/Hello.vt', here / 'Hello.vt')
    for file, call, name in [('check.py', '    r=subprocess.run(', 'compiler'),
                             ('literals.py', '    p=sp.run(', "'Verto.elf'")]:
        original = (root / 'work' / file).read_text()
        if original.count(call) != 1:
            raise ValueError('Unexpected historical test harness')
        # Add a mode line only for compilation. Keep all test expectations,
        # execution input bytes, and the unmarked baseline comparator intact.
        entry = f"""    if img == {name}:
        raw = data if isinstance(data,bytes) else data.encode('latin1')
        row, sep, body = raw.partition(b'\\n')
        data = row + sep + b'//%v1\\n' + body if sep else raw
"""
        (here / file).write_text(original.replace(call, entry + call))
        subprocess.run([sys.executable, file], cwd=here, check=True)

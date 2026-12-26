"""Independent prefix fixtures. One byte per node, including empty leaves."""
from functools import lru_cache
from pathlib import Path
from subprocess import run

from support import BUILD, target


@lru_cache(None)
def trees(pairs):
    if not pairs:
        return (b'0', b'.', b'*')
    return tuple(b'+' + left + right for n in range(pairs)
                 for left in trees(n) for right in trees(pairs - n - 1))


def compile_probe(tmp, names, source):
    # Compile through a real import so a missing export fails the check.
    root = Path(tmp)
    (root / 'Build.vt').write_text('check () => ("Probe","Run",())\n')
    (root / 'Probe').mkdir()
    (root / 'Probe/Project.vt').write_text(
        'Main () => (("Run.vt"),"",(("Structure","' + names + '")),"Run")\n')
    (root / 'Probe/Run.vt').write_text(Path('Probe.vt').read_text() + source)
    (root / 'Structure/source').mkdir(parents=True)
    for path in [Path('../Project.vt'), *Path('../source').glob('*.vt')]:
        (root / 'Structure' / path.relative_to('..')).write_bytes(path.read_bytes())
    proc = run([BUILD / 'supply', target('core'), root, 'check', root / 'input'],
               cwd=BUILD.parent, capture_output=True, timeout=60)
    assert proc.returncode == 0, proc.stderr[-1000:]
    image = root / 'check.elf'
    image.write_bytes(proc.stdout)
    return image

"""Host services for Python checks. Verto alone resolves project inputs."""
import fcntl
from functools import lru_cache
import os
from pathlib import Path
import re
from subprocess import run

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / 'build'
RUN = BUILD / 'run'
TARGETS = set()


@lru_cache(None)
def target(name):
    """Build once per invocation, sharing only successful results between checks."""
    if not re.fullmatch('[A-Za-z][A-Za-z0-9_]*', name):
        raise ValueError(name)
    session = Path(os.environ['VERTO_TEST_SESSION'])
    image = BUILD / (name + '.elf')
    TARGETS.add(name)
    stamp = session / name
    # Other checks may request this same image at the same instant.
    with (session / (name + '.lock')).open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not stamp.exists():
            run(['sh', 'tool/build.sh', 'tool/seed.elf', name, 'build/' + name,
                 os.environ.get('VERTO_POLICY', 'reuse')], cwd=ROOT, check=True)
            stamp.touch()
    return image


def execute(image, data=b'', *, reject=False):
    result = run([RUN, image], input=data, capture_output=True, timeout=60)
    assert result.returncode == int(reject) and not (reject and result.stdout), (
        image, result.returncode, data[:100], result.stderr[-500:])
    return result.stdout

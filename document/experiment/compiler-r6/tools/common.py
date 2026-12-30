"""Offline verification utilities. No source parsing or code generation in the build driver."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
R5 = ROOT / 'history/r5'
GUEST = ROOT / 'guest'
SEED = R5 / 'release/Verto.elf'
RELEASE = ROOT / 'release/Verto.elf'
SOURCE = ROOT / 'release/Verto.vt'
FLAGS = ['-std=gnu11','-O3','-fno-crossjumping','-fno-gcse','-fno-tree-tail-merge']


def require(condition, *details):
    if not condition:
        raise ValueError(*details)


def digest(data):
    if isinstance(data, Path):
        data = data.read_bytes()
    return hashlib.sha256(data).hexdigest()


def record(path, obj):
    Path(path).parent.mkdir(exist_ok=True, parents=True)
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n')


def run(elf, data=b'', *, vm=GUEST, status=0, expect=None, timeout=650, args=(), env=None):
    """Return bytes and the guest's own counters, rejecting traps even for negative tests."""
    if isinstance(data,Path):
        data = data.read_bytes()
    proc = subprocess.run([vm, elf, *args], input=data, capture_output=True, timeout=timeout, env=env)
    require(proc.returncode in (0,1) and (status is None or status==proc.returncode),
            'unexpected exit', str(elf), proc.returncode, proc.stderr[:380], proc.stdout[:24], digest(data))
    stats = json.loads(proc.stderr)
    require(stats['status']==proc.returncode and stats['size']==len(proc.stdout)
            and stats['steps']>0, 'guest counters', stats)
    if expect is not None:
        require(proc.stdout==expect, str(elf), len(data), digest(data), proc.stdout[:60], expect[:60])
    return proc.stdout, stats


def compile_file(compiler, source, dest, **opts):
    start = monotonic()
    binary, stats = run(compiler,source,**opts)
    require(binary.startswith(b'\x7fELF\x02\x01') and int.from_bytes(binary[96:104],'little')==len(binary),
            str(dest), 'incomplete ELF', len(binary))
    dest.write_bytes(binary)
    return dict(compiler=digest(compiler), source=digest(source), elf=digest(binary),
                seconds=round(monotonic()-start,3), guest=stats)

"""One-time seed transition from the last flat-project commit (needs its Git objects).

Reuse its own compiler description and source set. Only the new request handler
and the current Assembly fragments need adapting to the old input format.
"""
import re
import subprocess
import tempfile
from pathlib import Path

base = "ba39d2027ad39684ca8d2bede9754fa7639e9480"

def old(name):
    return subprocess.check_output(["git", "show", base + ":" + name])

def record(b):
    return str(len(b)).encode() + b":" + b + b","

description = (old("program/Library.vt") + old("program/compile/Project.vt")).decode()
description = (description
    .replace('"library/project/Compose.vt"', '"library/project/Compose.vt","Paths.vt","Visit.vt","Supply.vt"')
    .replace('Head Outside",ProjectImports', 'Head Outside Ready Read Invoke Targets Yes Absent",ProjectImports')
    .replace('ProjectImports(()),"Project"', 'ProjectImports(()),"Project Demand"')
    .replace('"",CompilerImports', '"Ready Read Invoke Targets",CompilerImports')
    .replace('("Sequence","Rev")', '("Sequence","Rev Cat")')
    .replace('("Project","Project")', '("Project","Project Demand")'))
changes = {"program/compile/Main.vt": "source/Compiler/source/Main.vt",
           "library/project/Describe.vt": "source/Assembly/source/Describe.vt",
           "Paths.vt": "source/Assembly/source/Paths.vt",
           "Visit.vt": "source/Assembly/source/Visit.vt", "Supply.vt": "source/Assembly/source/Supply.vt"}
packet = b'\0' + record(description.encode())
for name in re.findall(r'"([^"]+\.vt)"', description):
    data = Path(changes[name]).read_bytes() if name in changes else old(name)
    packet += record(name.encode()) + record(data)

with tempfile.TemporaryDirectory() as directory:
    work = Path(directory)
    seed, stage = work / 'old', work / 'stage'
    seed.write_bytes(old('seed/core.elf'))
    stage.write_bytes(subprocess.check_output(['build/run', seed], input=packet))
    result = subprocess.check_output(['build/supply', stage, 'source', 'core', work / 'core.src'])
    assert result == Path('tool/seed.elf').read_bytes()
print('PASS reproduced tool/seed.elf from', base)

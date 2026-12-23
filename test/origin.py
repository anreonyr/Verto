"""Reproduce the current seed from the flat project, through the last legacy reader."""
from io import BytesIO
from zipfile import ZipFile
import re
import subprocess
import tempfile
from pathlib import Path

base = "ba39d2027ad39684ca8d2bede9754fa7639e9480"

legacy = "8c9257d5e8014de1a545457864437196363f66b8"

def prior(name):
    return subprocess.check_output(["git", "show", legacy + ":" + name])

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
    data = prior(changes[name]) if name in changes else old(name)
    packet += record(name.encode()) + record(data)

with tempfile.TemporaryDirectory() as directory:
    work = Path(directory)
    seed, stage = work / 'old', work / 'stage'
    seed.write_bytes(old('seed/core.elf'))
    stage.write_bytes(subprocess.check_output(['build/run', seed], input=packet))
    archive = subprocess.check_output(['git', 'archive', '--format=zip', legacy, 'source'])
    with ZipFile(BytesIO(archive)) as snapshot:
        snapshot.extractall(work)

    def compile_core(compiler, root):
        return subprocess.check_output(['build/supply', compiler, root, 'core', work / 'core.src'])

    # The stored legacy seed is a comparison target only.
    tree = work / 'source'
    rebuilt = work / 'rebuilt'
    rebuilt.write_bytes(compile_core(stage, tree))
    assert rebuilt.read_bytes() == prior('tool/seed.elf')

    # Let the legacy parser read the new alphabet before feeding it the
    # migrated compiler. Only the two character codes change in this copy.
    lexer = tree / 'Reader/source/Lex.vt'
    text = lexer.read_text()
    for before, after in [('39 => Mark Quote', '63 => Mark Quote'),
                          ('96 => Mark Tick', '33 => Mark Tick')]:
        assert text.count('Kind ' + before) == 1
        text = text.replace('Kind ' + before, 'Kind ' + after)
    lexer.write_text(text)
    bridge = work / 'bridge'
    bridge.write_bytes(compile_core(rebuilt, tree))
    result = compile_core(bridge, 'source')
    assert result == Path('tool/seed.elf').read_bytes()
print('PASS reproduced tool/seed.elf from', base)

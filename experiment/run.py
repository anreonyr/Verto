"""Build the experiments outside the public target inventory and run them."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILD = ROOT / 'build'
OUT = BUILD / 'experiment'
SEED = ROOT / 'tool' / 'seed.elf'

# Standalone programs need no project reader. Keep a single Rewrite source for
# the native execution oracle and for input to the three-rule compiler.
STANDALONE = {
    'direct': 'Direct Wire Path',
    'bare': 'Bare Wire Rewrite',
    'reflect': 'Reflect Wire Rewrite',
    'image': 'Image Wire Shape Rules',
    'example': 'Example Shape Rules Rewrite Inside',
    'local': 'Local Stream',
}


def stage(directory):
    """Construct a private source root without copying or replacing Evaluator."""
    shutil.copyfile(HERE / 'Build.vt', directory / 'Build.vt')
    for name in ('Reader', 'Table', 'Exact', 'Sequence', 'Assembly', 'Interpreter', 'Octets'):
        shutil.copytree(ROOT / 'source' / name, directory / name)
    for name, folder in [('Relation', 'relation'), ('Dump', 'local')]:
        project = directory / name
        (project / 'source').mkdir(parents=True)
        for path in (HERE / folder).glob('*.vt'):
            dest = project if path.name == 'Project.vt' else project / 'source'
            shutil.copyfile(path, dest / path.name)


def compile_one(directory, compiler, name):
    if name in STANDALONE:
        folder = HERE / ('local' if name == 'local' else 'reflection')
        source = b'\n'.join((folder / (f + '.vt')).read_bytes()
                            for f in STANDALONE[name].split())
        cmd, data = [BUILD / 'run', compiler], b'\n' + source
    else:
        cmd = [BUILD / 'supply', compiler, directory, name, directory / (name + '.src')]
        data = b''
    p = subprocess.run(cmd, input=data, capture_output=True, timeout=240, cwd=ROOT)
    if p.returncode or not p.stdout.startswith(b'\x7fELF'):
        raise RuntimeError(name, compiler, p.stderr[-1800:])
    loaded = set(p.stderr.splitlines())
    if name not in STANDALONE:
        required = {b'read Reader/Pattern.vt', b'read Reader/Scope.vt'}
        if name == 'reader':
            required.add(b'read Dump/Export.vt')
        if name == 'forward':
            required.update({b'read Interpreter/Main.vt', b'read Relation/Step.vt',
                             b'read Relation/Form.vt', b'read Relation/Relation.vt'})
        if not required <= loaded or any(line.startswith(b'read Evaluator/') for line in loaded):
            raise RuntimeError(name, 'unexpected reader dependencies', required - loaded)
    if name in ('plain', 'proved'):
        law = {b'read Relation/Plain.vt', b'read Relation/Spine.vt'} & loaded
        expected = b'read Relation/Plain.vt' if name == 'plain' else b'read Relation/Spine.vt'
        if law != {expected}:
            raise RuntimeError(name, 'unexpected modules', law)
    return p.stdout


def build(generations):
    compilers = [SEED]
    tools = ['build/run', 'build/supply']
    if generations:
        tools.append('selfhost')
        compilers = [BUILD / f for f in ('core.elf', 'g2.elf', 'g3.elf')]
    subprocess.run(['make', *tools], cwd=ROOT, check=True)
    OUT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=OUT) as tmp:
        work = Path(tmp)
        stage(work)
        images = []
        for name in ('plain', 'proved', 'forward', 'reader', *STANDALONE):
            first = compile_one(work, compilers[0], name)
            for compiler in compilers[1:]:
                if compile_one(work, compiler, name) != first:
                    raise RuntimeError('generation mismatch', compiler, name)
            path = work / (name + '.elf')
            path.write_bytes(first)
            images.append(path)
            print(f'{name}: {len(first)} bytes', flush=True)
        for path in images:
            path.replace(OUT / path.name)
    if generations:
        print('PASS all ten experiment images agree across core, g2 and g3')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('build', 'demo', 'check'), nargs='?', default='demo')
    p.add_argument('--generations', action='store_true', help='rebuild with all three compilers')
    p.add_argument('--full', action='store_true', help='add native cases and nested normalization')
    opts = p.parse_args()
    if opts.full and opts.action != 'check':
        p.error('--full applies to check')
    if not __debug__:
        p.error('enable assertions')
    build(opts.generations)
    if opts.action == 'build':
        return
    if opts.action == 'demo':
        source = HERE / 'relation' / 'Cross.vt'
        result = subprocess.run([BUILD / 'run', OUT / 'forward.elf'], input=source.read_bytes(),
                                capture_output=True, check=True, timeout=60)
        assert result.stdout == b'8\n8\n7\n7\n'
        print('Cross.vt', *result.stdout.decode().splitlines(), flush=True)
    for folder in ('relation', 'reflection', 'local'):
        script = HERE / folder / (opts.action + '.py')
        extra = ['--full'] if opts.full and folder != 'reflection' else []
        print(f'\n{folder}', flush=True)
        subprocess.run([sys.executable, '-Bu', script, *extra], cwd=ROOT, check=True)


if __name__ == '__main__':
    main()

"""Reproduce the empty-string migration independently of the installed seed.

Run from the repository root after building build/run and build/supply.
Both source trees are pinned so later language changes cannot move the goal.
"""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from subprocess import check_output, run
from tempfile import TemporaryDirectory
from zipfile import ZipFile

BEFORE = 'c867df5309c0ace4086af0e886ceb9d03072809c'
AFTER = '0f166925e0337ce9645aeb8f33341426d67131b8'


def sources(revision, directory):
    archive = check_output(['git', 'archive', '--format=zip', revision + ':source'])
    with ZipFile(BytesIO(archive)) as files:
        files.extractall(directory / 'source')
    return directory / 'source'


def seed(revision):
    return check_output(['git', 'show', revision + ':tool/seed.elf'])


def verify(path, expected):
    digest = sha256(path.read_bytes()).hexdigest()
    if digest != expected:
        raise ValueError(f'{path.name} has unexpected SHA-256 {digest}')
    print(digest, path.name, flush=True)


def first_request(compiler, script):
    # Reproduce the first supply packet before any dependency has been read.
    packet = b'\x014:core,' + str(len(script)).encode() + b':' + script + b','
    result = run(['build/run', compiler], input=packet, capture_output=True)
    return result.returncode, result.stdout


def compile_core(compiler, tree, image):
    transcript = image.with_suffix('.src')
    with image.open('wb') as output:
        run(['build/supply', compiler, tree, 'core', transcript], stdout=output, check=True)
    return transcript


def check_empty(old, target):
    # Old syntax captures ~ in "core ~", but Choice binds only selector.
    script = (target / 'Build.vt').read_bytes()
    if first_request(old, script) != (1, b''):
        raise ValueError('expected the old reader to reject Build.vt')
    control = script.replace(b'selector,~', b'selector,()')
    if first_request(old, control) != (0, b'\x01Language/Compiler/Project.vt\0'):
        raise ValueError('unexpected first dependency after changing Choice')


def mark_empty(stage):
    # Only the old lexer changes. Its own empty group still uses ().
    lexer = stage / 'Language/Reader/source/Lex.vt'
    text = lexer.read_bytes().replace(b'        (126)\n', b'')
    lexer.write_bytes(text.replace(b'Kind (46)', b'Kind (126) => Mark (G(()))\nKind (46)'))


def reproduce(before, after):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        old = root / 'old.elf'
        old.write_bytes(seed(before))
        verify(old, 'fa7229bfbbdbe718c3089f37f652ee5ac2e68a1e4ba3b1ef0f03ddcb1aeaf1df')
        stage = sources(before, root / 'old')
        target = sources(after, root / 'new')

        check_empty(old, target)
        mark_empty(stage)
        reader = root / 'reader.elf'
        request = compile_core(old, stage, reader)
        verify(request, '5cc7e02e7e456fc347a875f912d742f9c82d9c505e0f21ca64291651ee079606')
        verify(reader, '6b30009c5f88b1bd27af14e99d4cfac31fd390a1fb68c3a0c0539eaae7eea2c6')

        result = root / 'core.elf'
        request = compile_core(reader, target, result)
        verify(request, '36769cccc619bd070f37a4a42b186d34b561a32c802924fffa591aa42918ed18')
        verify(result, '8be1e02860c858f1f972effd429bc707b0115683b36132fec37b2e3f0d908c19')
        # Fetch the target seed only after both compilations have finished.
        if result.read_bytes() != seed(after):
            raise ValueError('rebuilt core differs from the target seed')
        print('PASS empty-string migration', before, '->', after)


if __name__ == '__main__':
    reproduce(BEFORE, AFTER)

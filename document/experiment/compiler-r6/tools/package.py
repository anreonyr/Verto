#!/usr/bin/env python3
"""Retain a finished run or reproduce the distribution ZIP without using a Git checkout."""
import argparse
from pathlib import Path
import re
from shutil import copyfile
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from common import ROOT, R5, RELEASE, SOURCE, require, digest
from verify import data, GATES, HISTORICAL

FINAL = ROOT / 'logs/final'
MANIFEST = ROOT / 'DELIVERY.sha256'
BUNDLE = 'Verto-Compiler-r6'
RECORDS = {'.json', '.gz', '.log', '.diff', '.csv', '.tsv', '.txt', '.dot', '.ns', '.bin'}
FOLDERS = ['bridge', 'docs', 'history', 'logs', 'release', 'src', 'tests', 'tools', 'variants']
ENTRIES = ['.gitignore', 'Makefile', 'PROGRESS.md', 'README.md', 'TASK.md', 'verify.sh']


def evidence(folder):
    """Check every command digest and all named evidence before and after copying."""
    report = data(folder / 'summary.json')
    require(report['passed'] and report['compiler_sha256'] == digest(RELEASE)
            and report['source_sha256'] == digest(SOURCE), 'run does not match release')
    require(report['r6_rebuilt'] == digest(RELEASE) and
            set(report['stable_hashes'].values()) == {digest(RELEASE)}, 'different fixed point')
    require(set(report['gates']) == set(GATES), 'missing gate')
    for name, item in report['gates'].items():
        checks, paths = GATES[name]
        require(item['passed'] and item['commands'] == checks.split()
                and set(item['evidence']) == set(paths.split()), 'wrong evidence list', name)
        for rel, expected in item['evidence'].items():
            require(digest(folder / rel) == expected, 'wrong evidence bytes', rel)
    for name, command in report['checks'].items():
        require(command['exit'] == 0 and digest(folder / command['log']) == command['sha256'],
                'command failed or log changed', name)
    old = data(folder / 'history/logs/summary.json')
    require(old['passed'] and set(old['checks']) == HISTORICAL, 'wrong r5 set')
    for name, cmd in old['checks'].items():
        require(not cmd['exit'] and (folder / 'history/logs' / cmd['log']).is_file(),
                'r5 check missing', name)
    for name, expected in data(folder / 'logs/review.json')['documents'].items():
        require(digest(ROOT / f'docs/{name}.md') == expected, 'review changed', name)
    for name, entry in data(folder / 'modules/dependencies.json')['files'].items():
        require(digest(ROOT / 'src' / name) == entry['sha256'], 'module changed', name)
    for key, entry in data(folder / 'runtime/images/index.json').items():
        require(digest(folder / 'runtime/images' / (key + '.elf')) == entry['elf'], 'wrong fixture', key)
    return report


def retain(path):
    rel = path.as_posix()
    if path.suffix in RECORDS:
        return True
    if rel.startswith(('novel/', 'execution/diff/', 'runtime/images/', 'measure/samples/')):
        return path.suffix in ('.elf', '.vt')
    if rel.startswith('variants/') and path.name in ('cc.elf', 'g3.elf'):
        return True
    return rel in ('runtime/heap/wrong.vt', 'runtime/heap/wrong.elf',
                   'modules/publication/edit/Main.vt', 'bootstrap/r6/g1.elf')


def collect(folder, target):
    evidence(folder)
    require(not target.exists() and not target.is_relative_to(folder), 'use a fresh evidence folder')
    target.mkdir(parents=True)
    for path in sorted(folder.rglob('*')):
        key = path.relative_to(folder)
        if path.is_file() and retain(key):
            destination = target / key
            destination.parent.mkdir(exist_ok=True, parents=True)
            copyfile(path, destination)
            require(digest(path) == digest(destination), 'record copy changed', key)
    report = evidence(target)
    print('Archived', len(report['gates']), 'gates and', len(report['checks']), 'commands at', target)


def entries():
    files = [ROOT / name for name in ENTRIES]
    for folder in FOLDERS:
        for path in (ROOT / folder).rglob('*'):
            if '__pycache__' in path.parts or path.suffix == '.pyc':
                continue
            require(not path.is_symlink(), 'unexpected symlink', path)
            if path.is_file():
                files.append(path)
    return sorted(files, key=lambda p: p.relative_to(ROOT).as_posix())


def check_links():
    sources = [ROOT / 'README.md', ROOT / 'PROGRESS.md', *(ROOT / 'docs').glob('*.md')]
    for doc in sources:
        for ref in re.findall(r'\[[^\]\n]*\]\(([^)\n]+)\)', doc.read_text()):
            if '://' in ref or ref.startswith('#'):
                continue
            path = (doc.parent / ref.split('#', 1)[0]).resolve()
            require(path.is_relative_to(ROOT) and path.exists(), 'missing documentation link', doc, ref)


def archive(files, output, prefix):
    """Use fixed timestamps and stable permissions. Fail rather than overwrite an archive."""
    with ZipFile(output, 'x', compression=ZIP_DEFLATED, compresslevel=9) as bundle:
        for name, path in sorted(files.items()):
            item = ZipInfo(f'{prefix}/{name}', (2026, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (0o100755 if path.stat().st_mode & 0o111 else 0o100644) << 16
            bundle.writestr(item, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(output) as bundle:
        require(bundle.testzip() is None and len(bundle.infolist()) == len(files), 'bad archive')
        for name, path in files.items():
            require(digest(bundle.read(f'{prefix}/{name}')) == digest(path), 'bad ZIP member', name)
    print(digest(output), output, len(files), 'files,', output.stat().st_size, 'bytes')


def build(output):
    require(not output.is_relative_to(ROOT), 'choose a destination outside the project')
    require(not output.exists(), 'use a new archive path')
    evidence(FINAL)
    check_links()
    subprocess.run(['sha256sum', '--quiet', '-c', 'DELIVERY.sha256'], cwd=R5, check=True)
    files = {f.relative_to(ROOT).as_posix(): f for f in entries()}
    manifest = ''.join(f'{digest(path)}  {name}\n' for name, path in files.items()).encode()
    if MANIFEST.exists():
        require(MANIFEST.read_bytes() == manifest, 'existing manifest differs from current inputs')
    else:
        MANIFEST.write_bytes(manifest)
    subprocess.run(['sha256sum', '--quiet', '-c', MANIFEST.name], cwd=ROOT, check=True)
    files[MANIFEST.name] = MANIFEST
    archive(files, output, BUNDLE)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True)
    command = sub.add_parser('collect', help='copy raw evidence from a complete verification')
    command.add_argument('run', type=Path)
    command.add_argument('--to', default=FINAL, type=Path)
    command.set_defaults(action=lambda args: collect(args.run.resolve(), args.to.resolve()))
    command = sub.add_parser('zip', help='manifest and deterministic ZIP')
    command.add_argument('destination', type=Path)
    command.set_defaults(action=lambda args: build(args.destination.resolve()))
    args = parser.parse_args()
    args.action(args)

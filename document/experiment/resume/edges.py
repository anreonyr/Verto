"""Build small independent projects with the compiler and runner under test."""
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory


def records(data):
    assert data[:1] == b'\x01'
    offset = 1
    while offset < len(data):
        start = data.index(b':', offset) + 1
        size = data[offset:start-1]
        assert size.isdigit() and str(int(size)).encode() == size
        end = start + int(size)
        assert data[end:end+1] == b','
        yield data[start:end]
        offset = end + 1


def receipt(root, path):
    items = iter(records(path.read_bytes()))
    assert next(items) == b'test'
    assert next(items) == (root/'Build.vt').read_bytes()
    files = {}
    for raw in items:
        key = raw.decode('ascii')
        assert key and key not in files, key
        files[key] = next(items)
        if not key.startswith('@/'):
            assert files[key] == (root/key).read_bytes(), key
    return files


if not __debug__:
    raise RuntimeError('assertions required')
compiler = Path(sys.argv[1]).resolve(strict=True)
with TemporaryDirectory() as tmp:
    base = Path(tmp)
    root = base/'input'
    audit, image = base/'audit.src', base/'program.elf'
    calls = 0

    def write(key, data):
        file = root/key
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data if isinstance(data, bytes) else (data+'\n').encode())

    def project(name, parts, entry='Main', imports=''):
        write(f'Project/{name}.vt',
              f'Provide () => ("{name}","{name}",())\n'
              f'Main () => (({parts}),"",({imports}),"{entry}")')

    def app(parts, imports=''):
        project('App', parts, 'Run', imports)

    def build(label, want=b'Y'):
        global calls
        calls += 1
        proc = run(['build/supply', compiler, root, 'test', audit],
                   capture_output=True, timeout=45)
        if want is None:
            assert (proc.returncode, proc.stdout) == (1, b''), (label, proc.stderr[-500:])
            return
        assert proc.returncode == 0 and proc.stdout.startswith(b'\x7fELF'), (label, proc.stderr[-500:])
        image.write_bytes(proc.stdout)
        result = run(['build/run', image], input=b'', capture_output=True, timeout=10)
        assert (result.returncode, result.stdout) == (0, want), (label, result.stderr[-300:])
        files = receipt(root, audit)
        assert 'Project/Broken.vt' not in files and 'App/Unused' not in files
        return files

    write('Build.vt', 'test () => ("App","Run",())\ncopy () => ("Copy","Main",())\n'
                      'wrap () => ("Wrapper","Main",())\nunused () => ("Broken","Main",())')
    write('Project/Broken.vt', 'invalid !!!')
    write('App/Unused', 'invalid !!!')
    project('Copy', '"Main.vt"')
    write('Copy/Main.vt', 'Main xs => xs')
    body = b'Run () => (89)\n// \x00\xff\x80'
    write('App/first', body[:7])
    write('App/last', body[7:])
    write('App/empty', b'')
    inner = '((),"copy","Inside.vt",("first","empty","last"))'
    outer = f'((),"copy","Outside.vt",({inner},"empty"))'
    app(outer)
    files = build('binary inner and outer')
    inside, outside = '@/test/App/Inside.vt', '@/test/App/Outside.vt'
    assert [key for key in files if key.startswith('@/')] == [inside, outside]
    assert files[inside] == files[outside] == body and files['App/empty'] == b''
    before = audit.read_bytes(), image.read_bytes()
    write('App/Unused', 'another invalid file !!!')
    build('independent repeat')
    assert before == (audit.read_bytes(), image.read_bytes())
    write('App/last', body[7:].replace(b'89', b'90'))
    assert build('changed argument', b'Z')[outside] == body.replace(b'89', b'90')
    write('App/last', body[7:])
    print('PASS nested arguments, empty file, NUL, high bytes, changed and unrelated inputs', flush=True)

    # A generated empty string is a complete answer. Its key still counts.
    write('App/Source', body)
    app('((),"copy","Blank",("empty")),"Source"')
    assert build('empty answer')['@/test/App/Blank'] == b''
    write('App/Comment', b'// no final newline')
    app('"Comment","Source"')
    build('source boundaries insert newline')
    # Both declarations must conflict even if the first result is empty.
    blank = '((),"copy","Blank",("empty"))'
    app(f'"Source",{blank},{blank}')
    build('duplicate empty slot at end', None)
    app(f'((),"copy","Inside.vt",({inner}))')
    build('nested duplicate', None)
    print('PASS empty result, fragment boundary, duplicate sibling and nested slots', flush=True)

    # Build two distinct caller slots through the same producer. Its own
    # generated source is a single occurrence in the goal named wrap.
    project('Wrapper', '((),"copy","Make.vt",("Code"))')
    write('Wrapper/Code', 'Main xs => xs')
    app('((),"wrap","First",("Comment")),((),"wrap","Second",("Source"))')
    files = build('shared generated dependency')
    slots = {k:v for k,v in files.items() if k.startswith('@/')}
    assert slots == {'@/wrap/Wrapper/Make.vt': b'Main xs => xs\n',
                     '@/test/App/First': b'// no final newline',
                     '@/test/App/Second': body}, slots
    assert set(files) - slots.keys() == {'Project/App.vt','App/Source','App/Comment',
                                         'Project/Wrapper.vt','Wrapper/Code',
                                         'Project/Copy.vt','Copy/Main.vt'}
    print('PASS two consumer slots, one shared producer slot, exact physical closure', flush=True)

    app('((),"test","Bad",())')
    build('direct producer cycle', None)
    project('Wrapper', '((),"test","Loop",())')
    app('((),"wrap","Bad",())')
    build('indirect producer cycle', None)
    app(inner)
    write('Copy/Main.vt', 'Main () => ()')
    build('generator rejects nonempty input', None)
    write('Copy/Main.vt', 'Main xs => xs')
    app('"Missing"')
    build('no fallback for missing file', None)
    app('"Main.vt"', '("Peer","Step")')
    write('App/Main.vt', 'Run () => Step (1)\nRun (1) => (89)')
    project('Peer', '"Main.vt"', 'Step', '("App","Run")')
    write('Peer/Main.vt', 'Step xs => Run xs')
    assert set(build('recursive imports')) == {'Project/App.vt','Project/Peer.vt',
                                              'App/Main.vt','Peer/Main.vt'}
    print('PASS rejected direct and indirect producer cycles, failure, missing input, legal import cycle')
    print('PASS', calls, 'compiler invocations')

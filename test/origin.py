"""Rebuild the checkout seed from the pinned flat seed, never feeding a later seed back.

Run from the repository root after make build/run build/supply. With --save DIR
the new directory retains every compiler and its complete input for inspection.
"""
import argparse
from pathlib import Path
import re
from subprocess import PIPE, check_output, run
from tempfile import TemporaryDirectory

from upgrade import BEFORE, check_empty, compile_core, mark_empty, seed, sources, verify

FLAT = 'ba39d2027ad39684ca8d2bede9754fa7639e9480'
LEGACY = '8c9257d5e8014de1a545457864437196363f66b8'
KEYS = 'f3f314735213d0638ebee2a8271014eb6d392f0b'
UNIFIED = '5e7ef3c07b761791a6dbd9ebbbb8837c1a18fb3e'
LOCAL = '409f98b69c7bf07426d9b5609410e09bd3641ab7'
V11 = 'e54b9b58ff1f2f17f77ff36103c6221993b7c988'
V12 = '79306cb52cc588b15b604bf4771b9647d6b960a7'
V13 = '33aa355affce96b382f798d197d9c592a0ef7ada'


def old(path):
    return check_output(['git', 'show', FLAT + ':' + path])


def record(data):
    return b'%d:' % len(data) + data + b','


def flat_request(tree):
    # The flat compiler only accepts complete projects. Give it the later
    # demand implementation under the names its own descriptor can import.
    script = (old('program/Library.vt') + old('program/compile/Project.vt')).decode()
    script = (script
              .replace('"library/project/Compose.vt"', '"library/project/Compose.vt","Paths.vt","Visit.vt","Supply.vt"')
              .replace('Head Outside",ProjectImports', 'Head Outside Ready Read Invoke Targets Yes Absent",ProjectImports')
              .replace('ProjectImports(()),"Project"', 'ProjectImports(()),"Project Demand"')
              .replace('"",CompilerImports', '"Ready Read Invoke Targets",CompilerImports')
              .replace('("Sequence","Rev")', '("Sequence","Rev Cat")')
              .replace('("Project","Project")', '("Project","Project Demand")'))
    changes = {'program/compile/Main.vt': 'Compiler/source/Main.vt',
               'library/project/Describe.vt': 'Assembly/source/Describe.vt',
               'Paths.vt': 'Assembly/source/Paths.vt', 'Visit.vt': 'Assembly/source/Visit.vt',
               'Supply.vt': 'Assembly/source/Supply.vt'}
    packet = b'\0' + record(script.encode())
    for name in re.findall(r'"([^"]+\.vt)"', script):
        data = (tree / changes[name]).read_bytes() if name in changes else old(name)
        packet += record(name.encode()) + record(data)
    return packet


def single_input(tree):
    """Teach the #22 compiler just enough single-input syntax to read UNIFIED."""
    def change(file, before, after, count=1):
        path = tree / (file + '.vt')
        data = path.read_bytes()
        if data.count(before.encode()) != count:
            raise ValueError(f'unexpected spelling in {path}')
        path.write_bytes(data.replace(before.encode(), after.encode()))

    # Tight parentheses are groups too. Reuse LineItem to keep nested
    # applications together through stamping and resolution.
    change('Reader/source/Lex',
           'Lex ((40) rest) ((x) xs) acc => Lex rest () CallStart(Spelling(Rev(((x) xs))),acc)\n', '')
    group = 'Reader/source/Group'
    change(group, '    ?No ts => Fragments ts',
           '    ?No ts :: (((?W,_)) (_) _) => G OneItem(ts)\n    ?No ts => Fragments ts')
    change(group, '    (((?K,b)) bs) => (G(BitRun(((K(b)) bs))))',
           '    (((?K,b)) bs) => (G(BitRun(((K(b)) bs))))\n    ts :: (((?W,_)) (_) _) => (LineItem(ts))')
    change(group, '    ts => (Fragments(ts))',
           '    ts :: (((?W,_)) (_) _) => OneItem ts\n    ts => (Fragments(ts))')
    change('Reader/source/Scope', 'StampOne\n',
           'StampOne\n    (?LineItem,ts) path => LineItem Stamp(ts,path)\n')

    # Remove the argument-list layer at pattern, call and project entry.
    change('Reader/source/Scope', 'Numbered(Template(Resolve(args,Left,(),names)),())',
           'Numbered(Single(Template(Resolve(args,Left,(),names))),())')
    change('Reader/source/Pattern', '=> C name args', '=> C name Collapse(args)', 2)
    change('Assembly/source/Describe', 'P((),())', '()')
    change('Assembly/source/Visit', 'P((),())', '()', 2)

    # Begin must pass the input itself. Leave the old instruction count
    # intact so every existing runtime offset remains valid for this step.
    rest = '\n    Site 10 Plus(Cell(9),Cell(0))\n    Site 19 Plus(Cell(6),Cell(29))'
    change('Compiler/source/Machine/source/Runtime', '    Site 9 Plus(Cell(19),Cell(0))' + rest,
           '    Site 9 Memory(23,16)' + rest)


def observe(compiler, data, expected):
    result = run(['build/run', compiler], input=data, capture_output=True, timeout=120)
    if (result.returncode, result.stdout) != expected:
        raise ValueError(f'{compiler.name} unexpected reply: {result.returncode} {result.stdout[:100]!r}')


def check_prefix(legacy, prefix, request, keys):
    # With the old alphabet a repeated ?No is a duplicate variable.
    # Restoring all match prefixes in this pinned packet recovers the ELF.
    observe(legacy, request, (1, b''))
    observe(legacy, request.replace(b'?', b"'"), (0, b'\0' + keys.read_bytes()))
    for example, old, new in [(b'No\nMain ?No ?No ts => (0)', b"'", b'?'),
                              (b'\nMain () => (!Name)', b'`', b'!')]:
        previous = example.replace(new, old)
        observe(legacy, example, (1, b''))
        observe(prefix, previous, (1, b''))
        result = check_output(['build/run', prefix], input=example, stderr=PIPE)
        observe(legacy, previous, (0, result))


def check_single(old_reader, single, tree):
    # The dependency name is unchanged. Its descriptor is the first failure.
    key = b'Compiler/Project.vt'
    start = b'\1' + record(b'core') + record((tree / 'Build.vt').read_bytes())
    project = (tree / key.decode()).read_bytes()
    reply = b'\1' + b''.join(name + b'/Project.vt\0' for name in
                             (b'Sequence', b'Reader', b'Table', b'Octets', b'Assembly'))
    for compiler in (old_reader, single):
        observe(compiler, start, (0, b'\1' + key + b'\0'))
    request = start + record(key)
    observe(old_reader, request + record(project), (1, b''))
    observe(single, request + record(project), (0, reply))
    control = project.replace(b' (()) =>', b' () =>').replace(b'(_,()) => ()', b'_ () => ()')
    control = control.replace(b'(folder,(file : rest))', b'folder (file : rest)')
    observe(old_reader, request + record(control), (0, reply))


def reproduce(root):
    expected = {}
    for line in Path('test/origin.sha256').read_text().splitlines():
        digest, name = line.split()
        expected[name] = digest

    def checked(path):
        verify(path, expected.pop(path.name))
        return path

    def build(name, compiler, tree):
        image = root / (name + '.elf')
        checked(compile_core(compiler, tree, image))
        return checked(image)

    # This is the only stored compiler used as input.
    flat = root / 'flat.elf'
    flat.write_bytes(old('seed/core.elf'))
    checked(flat)
    tree = sources(LEGACY, root / 'legacy')
    request = root / 'demand.src'
    request.write_bytes(flat_request(tree))
    checked(request)
    demand = root / 'demand.elf'
    demand.write_bytes(check_output(['build/run', flat], input=request.read_bytes()))
    legacy = build('legacy', checked(demand), tree)

    lexer = tree / 'Reader/source/Lex.vt'
    data = lexer.read_bytes().replace(b'Kind 39 => Mark Quote', b'Kind 63 => Mark Quote')
    lexer.write_bytes(data.replace(b'Kind 96 => Mark Tick', b'Kind 33 => Mark Tick'))
    prefix = build('prefix', legacy, tree)
    tree = sources(KEYS, root / 'keys')
    keys = build('keys', prefix, tree)
    check_prefix(legacy, prefix, (root / 'keys.src').read_bytes(), keys)

    single_input(tree)
    single = build('single', keys, tree)
    tree = sources(UNIFIED, root / 'unified')
    check_single(keys, single, tree)
    transition = build('transition', single, tree)
    unified = build('unified', transition, tree)
    local = build('local', unified, sources(LOCAL, root / 'local'))
    tree = sources(BEFORE, root / 'grouped')
    # The old path reader cannot resolve the new (group, name) address.
    request = b'\1' + record(b'core') + record((tree / 'Build.vt').read_bytes())
    observe(unified, request, (1, b''))
    observe(local, request, (0, b'\1Language/Compiler/Project.vt\0'))
    grouped = build('grouped', local, tree)

    target = sources(V11, root / 'v11')
    check_empty(grouped, target)
    mark_empty(tree)
    reader = build('empty', grouped, tree)
    v11 = build('v11', reader, target)
    tree = sources(V12, root / 'v12')
    runtime = build('runtime', v11, tree)
    v12 = build('v12', runtime, tree)
    v13 = build('v13', v12, sources(V13, root / 'v13'))

    # The first pass still emits V1.3 code. Compile once more using
    # the new instruction selection before comparing with the checkout.
    tree = Path('source')
    bridge = root / 'bridge.elf'
    current = root / 'current.elf'
    compile_core(v13, tree, bridge)
    compile_core(bridge, tree, current)

    # Read all later seeds only after the final compiler has been built.
    if expected:
        raise ValueError(f'unused digests: {list(expected)}')
    for image, revision in [(legacy, LEGACY), (keys, KEYS), (unified, UNIFIED),
                            (local, LOCAL), (grouped, BEFORE), (v11, V11), (v12, V12), (v13, V13)]:
        if image.read_bytes() != seed(revision):
            raise ValueError(f'{image.name} differs from {revision}')
    if current.read_bytes() != Path('tool/seed.elf').read_bytes():
        raise ValueError('rebuilt compiler differs from the checkout seed')
    print('PASS flat seed through V1.3, all 8 checkpoints and the checkout seed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save', type=Path, help='retain inputs and images in a new directory')
    args = parser.parse_args()
    if args.save:
        args.save.mkdir(parents=True)
        reproduce(args.save)
    else:
        with TemporaryDirectory() as tmp:
            reproduce(Path(tmp))

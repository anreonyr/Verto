"""Run ordinary Verto project rules, compile the selected program, then run its ELF."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from support import BUILD, target

COMPILER = target('core')
if not __debug__:
    raise RuntimeError('Run the tests with assertions enabled')


def net(data):
    if isinstance(data, str):
        data = data.encode()
    return str(len(data)).encode() + b':' + data + b','


def packet(source, files):
    return b'\0' + net(source) + b''.join(net(path) + net(body) for path, body in files)


def literal(value):
    if isinstance(value, str):
        return '"' + value + '"'
    return '(' + ','.join(map(literal, value)) + ')'


def module(name, exports, imports=(), *, atoms='', files=None):
    return name, files if files is not None else (name,), atoms, imports, exports


def project(*modules, entry=('App', 'Run')):
    return 'Main () => ' + literal((entry, modules)) + '\n'


def execute(image, data):
    return run([BUILD / 'run', image], input=data, capture_output=True, timeout=60)


def reject(label, data):
    for image in (COMPILER, target('interpret')):
        result = execute(image, data)
        assert result.returncode == 1 and not result.stdout, (
            label, image.name, result.returncode, len(result.stdout), result.stderr[-400:])


def check(label, source, files, expected, data=b''):
    request = packet(source, files)
    # All positive inputs expecting an empty argument return numeric
    # atoms. Compare their spellings against the native byte stream.
    if not data and expected is not None:
        interpreted = execute(target('interpret'), request)
        assert interpreted.returncode == 0 and interpreted.stdout == b''.join(
            str(x).encode() + b'\n' for x in expected), (label, interpreted)
    if expected is None:
        reject(label, request)
        return
    built = execute(COMPILER, request)
    assert built.returncode == 0 and built.stdout.startswith(b'\x7fELF'), (
        label, built.returncode, built.stderr[-400:])
    with TemporaryDirectory() as directory:
        image = Path(directory) / 'test.elf'
        image.write_bytes(built.stdout)
        result = execute(image, data)
    assert (result.returncode, result.stdout) == (0, expected), (
        label, result.returncode, result.stdout[:80], result.stderr[-400:])
    return built.stdout


def standalone():
    # A rule head shadows an external name by its spelling. Two such
    # declarations must not be interned under the common marker Head.
    for names in ('', 'Main', 'A B', 'Main A B'):
        source = names + '\nMain () => (A(()),B(()))\nA () => 65\nB () => 66\n'
        result = execute(COMPILER, source.encode())
        assert result.returncode == 0, (names, result.stderr)
        with TemporaryDirectory() as directory:
            exe = Path(directory) / 'plain.elf'
            exe.write_bytes(result.stdout)
            actual = execute(exe, b'')
            assert (actual.returncode, actual.stdout) == (0, b'AB'), (names, actual)
    print('PASS standalone external names, distinct shadowed heads and Main')


def composition():
    # A rule computes the module name and constructs the project by substitution.
    computed = '''Main () => Describe Join("Ap","p")
Join () ys => ys
Join ((x) xs) ys => ((x) Join(xs,ys))
Describe app => ((app,"Run"),(("Lib",("lib.vt"),"",(),"Value"),(app,("app.vt"),"",(("Lib","Value","Get")),"Run")))
'''
    lib = module('Lib', 'Value', files=('lib.vt',))
    app = module('App', 'Run', (('Lib', 'Value', 'Get'),), files=('app.vt',))
    files = [('lib.vt', 'Value () => 65'), ('app.vt', 'Run () => (Get(()))')]
    direct = check('literal project', project(lib, app), files, b'A')
    generated = check('computed project', computed, files, b'A')
    reordered = check('reordered transport', project(lib, app), files[::-1], b'A')
    assert generated == reordered == direct, 'Equivalent descriptions changed the ELF'
    view = module('View', 'Get', (('Lib', 'Value', 'Get'),), files=())
    client = module('App', 'Run', (('View', 'Get'),), files=('app.vt',))
    via = check('no wrapper for re-export', project(lib, view, client), files, b'A')
    assert via == direct, 'A pure re-export changed the ELF'
    check('forward import', project(app, lib), files, b'A')
    check('missing file', project(lib, app), files[1:], None)
    check('missing provider', project(app), files[1:], None)
    check('duplicate path', project(lib, app), files + files[:1], None)
    check('duplicate module', project(lib, lib, app), files, None)
    check('unknown export', project(lib, app), [('lib.vt', 'Other () => 65'), files[1]], None)
    check('local shadows import', project(lib, app),
          [files[0], ('app.vt', 'Run (Get) => (Get)')], b'Z', b'Z')
    check('import conflicts with head', project(lib, app),
          [files[0], ('app.vt', 'Run () => (Get(()))\nGet () => 88')], None)
    print('PASS computed project, imports, file lookup and duplicate declarations')


def scope():
    left = module('Left', 'Value')
    right = module('Right', 'Value')
    a, b = ('Left', 'Value', 'A'), ('Right', 'Value', 'B')
    files = [('Left', 'Value () => Pick ()\nPick _ => 65\nPick () => 88'),
             ('Right', 'Value () => Main ()\nMain () => Pick ()\nPick () => 66'),
             ('App', 'Run () => (A(()),B(()))')]
    app = module('App', 'Run', (a, b))
    check('private Pick and Main, ordered clauses', project(left, right, app), files, b'AB')
    check('independent providers', project(right, left, app), files, b'AB')
    swapped = module('App', 'Run', (('Right', 'Value', 'A'), ('Left', 'Value', 'B')))
    check('only bindings change targets', project(left, right, swapped), files, b'BA')
    check('no implicit visibility', project(left, right, app),
          files[:2] + [('App', 'Run () => (Pick(()))')], None)
    for label, links in [
        ('private import', (('Left', 'Pick', 'A'), b)),
        ('ambiguous import', (a, b, ('Right', 'Value', 'A'))),
        ('duplicate import', (a, b, a)),
    ]:
        check(label, project(left, right, module('App', 'Run', links)), files, None)
    # The repeated Key has the same spelling and lexical path in both modules.
    for definition in ['Value () => !Blue', 'Value () => (!Blue)']:
        tags = [('Left', definition), ('Right', definition),
                ('App', 'Run () => Test A(()) B(())\nTest #x #x => (89)\nTest _ _ => (78)')]
        check('independent keys', project(left, right, app), tags, b'N')
        aliases = module('App', 'Run', (a, ('Left', 'Value', 'B')))
        check('two aliases share identity', project(left, aliases), tags[::2], b'Y')
    # Two different boundaries in the bytes ABC cannot denote the same name.
    imports = (('AB', 'C', 'A'), ('A', 'BC', 'B'))
    check('module and name boundary',
          project(module('AB', 'C'), module('A', 'BC'), module('App', 'Run', imports)),
          [('AB', 'C () => 65'), ('A', 'BC () => 66'), files[-1]], b'AB')
    print('PASS private heads, clause priority, key identity, aliases and lexical scope')


def exports():
    lib = module('Lib', 'Value Blue')
    app = module('App', 'Run', (('Via', 'Get Tint'),))
    files = [('Lib', 'Value () => !Blue'), ('Via', 'Local () => 0'),
             ('App', "Run () => Test Get(())\nTest ?Tint => (89)\nTest _ => (78)")]
    links = (('Lib', 'Value', 'Get'), ('Lib', 'Blue', 'Tint'))
    via = module('Via', 'Get Tint', links)
    check('re-exported rule and tag', project(app, via, lib), files, b'Y')
    check('private tag', project(app, via, module('Lib', 'Value')), files, None)
    check('no implicit re-export', project(app, module('Via', 'Get', links), lib), files, None)
    check('tag is not executable', project(lib, entry=('Lib', 'Blue')), files[:1], None)
    check('alias of tag is not executable', project(via, lib, entry=('Via', 'Tint')),
          files[:2], None)
    check('shared atom in a pattern', project(module('App', 'Run', atoms='Blue')),
          [('App', "Run () => Test Blue\nTest ?Blue => (89)")], b'Y')
    # Two facades expose one declaration under different names. Neither
    # facade requires a source file or a wrapper, even as the entry point.
    left = module('Left', 'A', (('Lib', 'Value', 'A'),), files=())
    right = module('Right', 'B', (('Lib', 'Value', 'B'),), files=())
    both = module('App', 'Run', (('Left', 'A'), ('Right', 'B')))
    test = 'Run () => Test A(()) B(())\nTest #x #x => (89)\nTest _ _ => (78)'
    check('diamond through empty modules', project(left, right, both, lib),
          [files[0], ('App', test)], b'Y')
    check('re-exported entry', project(left, module('Lib', 'Value'), entry=('Left', 'A')),
          [('Lib', 'Value () => (65)')], b'A')
    check('unused private import', project(module('App', 'Run'), left, module('Lib', '')),
          [('Lib', 'Value () => (65)'), ('App', 'Run () => (66)')], None)
    check('empty interface has no definitions', project(module('App', 'Run', files=())), [], None)
    print('PASS explicit re-exports, empty modules, diamond, shared atoms and callable entry selection')


def recursion():
    even = 'Even () => 65\nEven ((_) xs) => Odd xs'
    odd = 'Odd () => 66\nOdd ((_) xs) => Even xs'
    run_even = 'Run () => (Even((1,2)),Even((1)))'
    check('local recursion', project(module('App', 'Run')),
          [('App', '\n'.join((run_even, odd, even)))], b'AB')
    e = module('E', 'Even', (('O', 'Odd'),))
    o = module('O', 'Odd', (('E', 'Even'),))
    app = module('App', 'Run', (('E', 'Even'),))
    files = [('App', run_even), ('O', odd), ('E', even)]
    check('mutual recursion', project(app, e, o), files, b'AB')
    check('mutual recursion swapped', project(o, app, e), files, b'AB')
    e = module('E', 'Even', (('O', 'Odd', 'Even'),))
    o = module('O', 'Odd', (('E', 'Even', 'Odd'),))
    check('ungrounded cycle', project(app, e, o),
          [files[0], ('O', 'Other () => 1'), ('E', 'Other () => 2')], None)
    print('PASS local and cross-module recursion, rejection of unbound cycles')


def syntax_and_order():
    seq = module('Seq', 'Join')
    files = [('Seq', 'Join () ys => ys\nJoin ((x) xs) ys => ((x) Join(xs,ys))'),
             ('App', 'Run (p,q : xs) => Join xs (p,q)')]
    app = project(seq, module('App', 'Run', (('Seq', 'Join'),)))
    check('explicit dependency', app, files, b'cdab', b'abcd')
    check('imports cannot change grouping', app,
          [files[0], ('App', 'Run (p,q : xs) => (xs (p) (q))')], None)
    check('no ambient Join', project(seq, module('App', 'Run')), files, None)
    files = [('one', 'Pick _ => 65 // no final newline'),
             ('two', 'Pick () => 66'), ('call', 'Run () => (Pick(()))')]
    for paths, expected in [(('one', 'two', 'call'), b'A'), (('two', 'one', 'call'), b'B')]:
        check('declared fragment order', project(module('App', 'Run', files=paths)), files, expected)
    print('PASS only explicit Join uses a binding, fragments retain declared order')


def framing_and_entry():
    app = module('App', 'Run')
    source = project(app)
    body = b'Run s :: (a,b) => s{a => b,b => a}\n'
    files = [('App', body)]
    comment = b'// ,9:fake,\0\x0c\xff\n'
    check('binary boundaries', comment + source.encode(), [('App', comment + body)],
          b'\xff\0', b'\0\xff')
    for label, description in [
        ('private entry', project(module('App', ''))),
        ('absent module', project(app, entry=('Other', 'Run'))),
        ('duplicate export', project(module('App', 'Run Run'))),
        ('duplicate atom', project(module('App', 'Run', atoms='X X'))),
        ('atom as entry', project(module('App', 'Main', atoms='Main'), entry=('App', 'Main'))),
        ('empty module name', project(module('', 'Run', files=('App',)), entry=('', 'Run'))),
        ('malformed descriptor', 'Main () => (("App","Run"),(("App",("App"))))\n'),
    ]:
        check(label, description, files, None)
    valid = packet(source, files)
    for label, malformed in [
        ('no descriptor', b'\0'),
        ('invalid decimal', b'\0X' + valid[1:]),
        ('noncanonical length', b'\0' + b'0' + valid[1:]),
        ('missing comma', valid[:-1]),
        ('wrong terminator', valid[:-1] + b';'),
        ('truncated payload', valid[:-3]),
        ('unpaired file name', valid + net('dangling')),
        ('trailing garbage', valid + b'\0'),
    ]:
        reject(label, malformed)
    print('PASS binary-safe framing, malformed records and invalid entry points')


def reserved_identities():
    # Names can be computed from bits, independently of the ASCII literal reader.
    # Byte 254 already has a label in the native runtime. A label alone cannot
    # authorize a program entry. Neither can an atom spelling a private A.B key.
    for label, bits in [
        ('runtime label', '((.*******))'),
        ('private owner and declaration', '((*.******),(*.....*.),(........),(.*....*.))'),
    ]:
        source = f'''Main () => Describe {bits}
Describe x => (("App",x),(("A",("a"),"",(),""),("App",("app"),x,(),x)))
'''
        check(label, source, [('a', 'B () => (65)'), ('app', 'Other () => ()')], None)
    # Validate the shared vocabulary even if the bad atom is never referenced.
    invalid = 'Main () => (("App","Run"),(("App",("app"),((*.******)),(),"Run")))\n'
    check('non-ASCII atom', invalid, [('app', 'Run () => (65)')], None)
    print('PASS runtime and module identities stay outside the source vocabulary')


if __name__ == '__main__':
    standalone()
    composition()
    scope()
    exports()
    recursion()
    syntax_and_order()
    framing_and_entry()
    reserved_identities()

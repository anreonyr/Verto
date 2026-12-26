"""Use recorded project inputs, without applying the resulting rules."""
from support import execute, target


def records(*parts):
    return b''.join(b'%d:' % len(p) + p + b',' for p in parts)


def report(packet):
    return execute(target('origins'), packet).decode('ascii').splitlines()


# Flat projects can compute their own declaration. Preserve the public
# alias even though the private implementation would never return.
flat = b"""Main ~ => (("App","Run"),(Client ~,Provider ~))
Client ~ => ("App",("client"),"",(("Lib","Value","Get")),"Run")
Provider ~ => ("Lib",("provider"),"Flag",~,"Value")
"""
parts = (b'client', b'Run ~ => Get ~', b'provider', b'Value x => Value x')
packet = b'\0' + records(flat, *parts)
assert report(packet) == [
    'E\tApp\tRun', 'U\tApp\t', 'F\tApp\tclient', 'I\tApp\tGet\tLib\tValue',
    'X\tApp\tRun', 'D\tApp\tRun', 'U\tLib\t', 'F\tLib\tprovider',
    'A\tLib\tFlag', 'X\tLib\tValue', 'D\tLib\tValue',
]
for byte in (b'\t', b'\n', b'\r', b'\0'):
    bad = b'client' + byte + b'x'
    data = records(flat.replace(b'client', bad), bad, *parts[1:])
    execute(target('origins'), b'\0' + data, reject=True)

# Replay the actual file requests. The generated report sees both arms
# of Value before the unresolved use in the second arm is compiled.
files = {
    b'App/Project.vt': b'Main ~ => (("Run.vt"),"",(("Via","Get","Flip")),"Run")',
    b'Via/Project.vt': b'Main ~ => (~,"",(("Lib","Value","Get")),"Get")',
    b'Lib/Project.vt': b'Main ~ => (("A.vt","B.vt"),"",~,"Value")',
    b'Lib/A.vt': b'First _ => 0 // no final newline',
    b'Lib/B.vt': b'Value\n    ~ => 65\n    0 => Missing ~',
    b'App/Run.vt': b'Run ~ => (Flip ~)',
}
request = b'\1' + records(b'probe', b'probe ~ => ("App","Run",~)')
execute(target('origins'), request, reject=True)
while files:
    batch = execute(target('core'), request)
    assert batch.startswith(b'\1') and batch.endswith(b'\0')
    for key in batch[1:-1].split(b'\0'):
        request += records(key, files.pop(key))
execute(target('core'), request, reject=True)
assert report(request) == [
    'E\tApp\tRun', 'U\tLib\tLib/Project.vt', 'F\tLib\tLib/A.vt',
    'F\tLib\tLib/B.vt', 'X\tLib\tValue', 'D\tLib\tFirst', 'D\tLib\tValue',
    'D\tLib\tValue', 'U\tVia\tVia/Project.vt', 'I\tVia\tGet\tLib\tValue',
    'X\tVia\tGet', 'U\tApp\tApp/Project.vt', 'F\tApp\tApp/Run.vt',
    'I\tApp\tFlip\tVia\tGet', 'X\tApp\tRun', 'D\tApp\tRun',
]
print('PASS flat and demand origins, computed aliases, fragments and expanded heads')

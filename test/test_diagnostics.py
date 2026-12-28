"""Exercise the real guests and the optional stderr channel, including lazy failures."""
from subprocess import run
import sys
from unittest.mock import patch

from support import ROOT, execute, target

sys.path.insert(0, str(ROOT / 'tool'))
from diagnose import diagnose, inspect, labels

for goal in ('core', 'interpret', 'map', 'mixed', 'symbols', 'widths', 'origins'):
    target(goal)


def check(goal, source, *notes, expected=None, data=b''):
    if isinstance(source, str):
        source = source.encode()
    rc, payload, message = diagnose(goal, 'sample.vt', source, data)
    if expected is not None:
        assert (rc, payload, message) == (0, expected, ''), (goal, source, message)
    else:
        assert (rc, payload) == (1, b''), (goal, source, rc, payload[:40])
        for note in notes:
            assert note in message, (goal, note, message)
    return message


swap = 'Swap s[24] :: [n[8], a, b] => s{a => b, b => a}'
for goal in ('map', 'mixed'):
    payload = execute(target(goal), swap.encode())
    if goal == 'map':
        assert payload == b's 0 24 8\nn 0 8 8\na 8 8 8\nb 16 8 8\n'
    else:
        assert payload == bytes.fromhex('0343250083431500a30065002301750067800000')
    check(goal, swap, expected=payload)
    check(goal, swap.replace('s{a => b, b => a}', '(b, a)'),
          ':1:22: width-missing: Swap', 'a + b = 16 bits', 'n = 8 bits', 's = 24 bits')
    check(goal, swap.replace('24', '23'), 'width-conflict', 'a + b = 15 bits',
          ':1:6: width: Swap: s = 23 bits', ':1:16: width: Swap: n = 8 bits',
          ':1:33: write: Swap: width(a) = width(b)', ':1:41: write:')
    check(goal, '// Swap 24\r\nMove row[23] :: [tag[2], left, right] => row{left => right, right => left}',
          ':2:6: width: Move', 'left + right = 21 bits', 'width(left) = width(right)')
    # The first reverse arrow is inside the update. Only the outer
    # arrow locates the head. A physical tab still counts as one byte.
    check(goal, '\ts{b <= a, a <= b} <= Swap s[23] :: [n[8], a, b]',
          ':1:44: width-conflict: Swap', ':1:47: field: Swap', ':1:28: width: Swap',
          ':1:38: width: Swap', ':1:9: write: Swap', ':1:17: write: Swap')
    msg = check(goal, 'Read s[8] => *\nTag ~ => (!Blue,(!Blue),!Blue)\nOther ~ => (!Blue)',
                ':2:12: duplicate-declaration', ':2:26: duplicate-declaration')
    assert msg.count('duplicate-declaration') == 2
    # One unresolved run cannot hide a contradiction in a different run.
    msg = check(goal, 'Read data[17] :: [x,y,z[_]@8,w] => data{z => w,w => z}',
                'width-conflict', 'z + w = 9 bits')
    assert 'width-missing' not in msg
    # Group scope survives a line break. Names in other clauses, updates
    # and nested declarations are independent of the failing sites.
    msg = check(goal, 'Read s[8] => *\nTag ~ => !Blue\nOther ~ => !Blue\nLocal ~ => (!Blue)',
                ':2:11: duplicate-declaration', ':3:13: duplicate-declaration', 'Blue')
    assert 'Local' not in msg
    double = 'Read s[8] :: [a[4],b[4]] => s{a => b,a => b}'
    msg = check(goal, double + '\nOther a => a\nNext s[8] :: [a[4],b[4]] => s{a => a}',
                ':1:31: overlapping-targets', ':1:38: overlapping-targets')
    assert 'Other' not in msg and 'Next' not in msg
    msg = check(goal, double + '\n' + double.replace('Read', 'Next'),
                'overlapping-targets', ':1:31: candidate:', ':2:31: candidate:')
    assert msg.count('candidate:') == 4
    msg = check(goal, 'Swap s[23] :: [n[8], a, b] => s{\n    a => b\n    b => a\n}',
                'width-conflict', ':2:5: write:', ':3:5: write:')
    assert msg.count(': field:') == 1


# map can finish without ever needing the body or the final physical write.
for source, notes in [
    ('Read s[8] :: [a[4],b[4]] => s{a => missing}', (':1:36: unresolved-value', 'missing')),
    ('Read s[8] :: [a[1], b[7]] => Flip a\nFlip\n    . => *\n    * => Missing ~',
     (':4:10: unresolved-value: Flip', 'Missing')),
    ('Read s[8] => U Form s\nForm #v => v\nU r => r{r => r}', (':3:8: missing-site', 'call: Read')),
    ('Read s[8] :: [a[4],b[4]] => U (a,a)\nU r :: (x,y) => r{x => y,y => x}',
     (':2:17: overlapping-targets', 'call: Read')),
]:
    check('map', source, expected=execute(target('map'), source.encode()))
    check('mixed', source, *notes)
check('mixed', 'Read s[8] => 65', 'missing-width', '65')
print('PASS solved layouts, width evidence, original locations and writeback', flush=True)

for goal in ('run', 'interpret'):
    check(goal, 'Main ~ => Pick 0\nPick 1 => (65)\nPick _ => (66)',
          expected=b'B' if goal == 'run' else b'66\n')
    check(goal, 'Main ~ => Drop Loop ~\nDrop _ => (65)\nLoop x => Loop x',
          expected=b'A' if goal == 'run' else b'65\n')
    check(goal, 'Main ~ => Pick Fail 0\nPick 1 => (65)\nPick _ => (66)\nFail 1 => 0',
          ':1:16: demand-failed', 'no matching clause for Fail')
    check(goal, 'Main ~ => Fail 0\nFail 1 => 11', ':1:11: no-rule', 'Fail')
    check(goal, 'Main 0 => (65)', ':1:1: no-rule', 'Main')
    check(goal, 'Main ~ => (65,Fail 0)\nFail 1 => 0', 'demand-failed', 'Fail')
    check(goal, 'Main ~ => (Fail 0 : ~)\nFail 1 => 0', ':1:12: demand-failed', 'Fail')
    check(goal, 'Main ~ => (65 : Fail 0)\nFail 1 => 0', ':1:17: demand-failed', 'Fail')
    check(goal, 'Main ~ => (65,66 : Fail 0)\nFail 1 => 0', ':1:20: demand-failed', 'Fail')
    # Resolve occurrences after path expansion. A captured spelling is
    # neither a missing name nor a possible call to the failed head.
    msg = check(goal, 'Main ~ => Missing ~\nTag Missing => Missing',
                ':1:11: unresolved-name: Main')
    assert 'candidate:' not in msg
    msg = check(goal, 'Main ~ => Fail 0\nFail 1 => 0\nTag Fail => Fail\nOther ?Fail => 0',
                ':1:11: no-rule: Main')
    assert 'candidate:' not in msg
    # The first arm binds the shared result. The second still needs it.
    shared = 'Main ~ => (65)\nBranch\n    Missing <=\n        Missing\n        '
    check(goal, shared + '*', ':3:5: unresolved-name: Branch')
    check(goal, shared + 'Missing', expected=b'A' if goal == 'run' else b'65\n')
    check(goal, 'Main ~ => (65)\nBranch\n    !\n        Left => 1\n        Left => 0',
          ':4:9: duplicate-declaration: Branch', ':5:9: duplicate-declaration: Branch')
    # AsItem makes the multi-token declaration a group of its own.
    check(goal, 'Main ~ => (65)\nTag ~ => (\n   !Missing\n   Missing\n)',
          ':4:4: unresolved-name: Tag')
    check(goal, 'Main ~ => (65)\nTag ~ => (Missing,!Missing)',
          expected=b'A' if goal == 'run' else b'65\n')
    check(goal, '// Missing\r\n\tMain ~ => ("Missing //",Missing ~)',
          ':2:26: unresolved-name: Main')
    # No syntactic use proves which occurrence was taken, especially
    # for the implicit entry and for calls inside their own rule.
    msg = check(goal, 'Main 0 => (65)\nUnused ~ => Main 0',
                ':1:1: no-rule: Main', ':2:13: candidate: Unused')
    assert ':2:13: no-rule:' not in msg
    for rule, position in [('F 0 => F 1', ':2:8:'), ('F\n    0 => F 1', ':3:10:')]:
        msg = check(goal, 'Main ~ => F 0\n' + rule, ':2:1: no-rule: F',
                    ':1:11: candidate: Main', position + ' candidate: F')
        assert ':1:11: no-rule:' not in msg
    msg = check(goal, 'Main ~ => Pick (Fail 0,Fail 1)\nPick (x,_) => (x)\nFail 1 => 3',
                'candidate:', 'no matching clause for Fail')
    assert ':1:24: demand-failed' not in msg
check('run', 'Main x => x', expected=b'\0A\xff', data=b'\0A\xff')
check('run', 'Main ~ => (65,007)', 'invalid-output')
check('core', 'Main ~ => Foo<Bar ~// Foo<Bar', ':1:11: unresolved-name', 'Foo<Bar')
check('core', 'Main ~ => foo// comment', ':1:11: unresolved-name', 'foo')


# Identical blocks can have different last observers. Both folded and
# dynamic failures must retain the actual head, even on the output path.
direct = 'Main ~ => F 0\nMain _ => G 0\nF 1 => (65)\nG 1 => (65)'
guard = 'Main (0 : x) => F x\nMain x => G x\nF ~ => (65)\nG ~ => (65)'
for data, name, line in [(b'', 'F', 1), (b'x', 'G', 2)]:
    check('run', direct, f':{line}:11: no-rule:', f'no matching clause for {name}', data=data)
    check('run', guard, f':{line}:', f'no matching clause for {name}', data=data or b'\0x')
    check('run', 'Main ~ => F Fail 0\nMain _ => G Fail 0\nF x => x\nG x => x\nFail 1 => 0',
          'demand-failed', f'Fail, required by {name}', data=data)
    check('run', 'Main (0 : x) => F Fail x\nMain x => G Fail x\n'
          'F ~ => (65)\nG ~ => (65)\nFail ~ => 3',
          'demand-failed', f'Fail, required by {name}', data=data or b'\0x')

# A projection may demand a nested item without the output validator.
msg = check('run', 'Main ~ => Test (7,8,Fail 0)\nTest #x => First x\n'
            'First (a : _) => (a)\nFail 1 => 11', ':1:21: demand-failed', 'Fail')
assert 'required by output' not in msg
check('run', 'Main ~ => (65 : Fail 0)\nFail 1 => 0', 'Fail, required by output')
check('run', 'Main ~ => Pick Fail 0\nPick _ => (66)\nFail 1 => 0', expected=b'B')


def addresses(source):
    return {name: pc for pc, name in labels(execute(target('symbols'), b'\n' + source.encode()))}


# Without a local observation both constructors and tail calls still share.
for body in ['(65)', 'Emit ~']:
    same = addresses(f'Main ~ => F 0\nMain _ => G 0\nF _ => {body}\nG _ => {body}\nEmit _ => (65)')
    assert same[b'F'] == same[b'G'], same

# A bare reference forces the result. The same reference under a
# constructor remains suspended, even one or two children down.
for arg, pattern, result in [
    ('Fail 0', 'x', 'x'),
    ('(Fail 0,1)', '(x,y)', 'x'),
    ('(1 : Fail 0)', '(y : x)', 'x'),
    ('(7,8)', '(x,y)', '(x,y)'),
]:
    prefix = f'Main ~ => A {arg}\nMain _ => B {arg}\nFail 1 => 0\n'
    for body, shared in [(result, False), (f'({result})', True)]:
        source = prefix + f'A {pattern} => {body}\nB {pattern} => {body}'
        pcs = addresses(source)
        assert (pcs[b'A'] == pcs[b'B']) == shared, pcs

# Joining the two calls may erase both call frames. The producer still
# owns rejection and pattern demand. The consumer owns a forced return.
joined = 'Main x => Read Produce x\nRead (v : _) => (v)\nProduce ~ => (65)'
assert set(addresses(joined)) == {b'Main'}
# When the last alternative returns a constant, it has no remaining
# local observer. Keep the ordinary residual key, including its prefix.
total = joined + '\nProduce _ => (66)'
pcs = addresses(total)
assert set(pcs) == {b'Main', b'\xffMain'}
view = execute(target('symbols'), b'\2\n' + total.encode())
assert list(labels(view, diagnostic=True)) == [
    (pcs[b'Main'], b'Produce', b'Read'), (pcs[b'\xffMain'], b'\xffMain', b''),
]
check('run', total, expected=b'A')
check('run', total, expected=b'B', data=b'x')
check('run', joined, expected=b'A')
check('run', joined, ':1:16: demand-failed', 'Produce, required by Read', data=b'x')
check('run', 'Main ~ => Take Wrap 0\nTake (x : _) => (x)\n' + joined.replace('Main', 'Wrap'),
      ':3:16: demand-failed', 'Produce, required by Read')
through = ('Main ~ => Wrap {}\nWrap x => Read Produce x\nRead (v : _) => v\n'
           'Produce (~ : x) => (x)\nFail 1 => (65)')
check('run', through.format('Fail 0'), 'Fail, required by Produce')
check('run', through.format('(~ : Fail 0)'), 'Fail, required by Read')
print('PASS folded guards, distinct observers, shared results and joined calls', flush=True)


def record(data):
    return b'%d:' % len(data) + data + b','


def packet(provider, imported='Value', app=b'Run ~ => (Flip ~)', atoms=b''):
    descriptor = (b'Main ~ => (("App","Run"),(("App",("App.vt"),"' + atoms + b'",(("Via","Get","Flip")),"Run"),'
                  b'("Via",~,"",(("Lib","' + imported.encode() + b'","Get")),"Get"),'
                  b'("Lib",("Lib.vt"),"",~,"Value")))')
    if isinstance(provider, tuple):
        descriptor = descriptor.replace(b'("Lib.vt")', b'("First.vt","Second.vt")')
        files = (b'First.vt', provider[0], b'Second.vt', provider[1])
    else:
        files = (b'Lib.vt', provider)
    return b'\0' + b''.join(map(record, (descriptor, b'App.vt', app, *files)))


for goal in ('run', 'interpret'):
    # A physical fragment may start in the middle of a rule.
    for first, second, column in [
        (b'Value\n    ~ =>', b'        Missing ~', 9),
        (b'Value', b'    Missing ~ <= ~', 5),
    ]:
        source = packet((first, second))
        check(goal, source, f'Second.vt:1:{column}: unresolved-name: Value',
              'Via.Get -> Lib.Value', 'App.Flip -> Via.Get')
    check(goal, packet(b'Value 0 => 65'), 'Lib.vt:1:1:', 'App.Flip -> Via.Get', 'Via.Get -> Lib.Value')
    check(goal, packet(b'Value\n    ~ => 65\n    0 => Missing ~'),
          'Lib.vt:3:10: unresolved-name', 'App.vt:1:11: use:', 'Via.Get -> Lib.Value')
    msg = check(goal, packet(b'Value 0 => 65\nUnused ~ => Value 0'),
                'Lib.vt:1:1: demand-failed: Value', 'Lib.vt:2:13: candidate: Unused',
                'App.vt:1:11: use:', 'Via.Get -> Lib.Value')
    assert 'Lib.vt:2:13: demand-failed' not in msg
    msg = check(goal, packet(b'Value 0 => 65', app=b'Run ~ => (Flip ~)\nTag ~ => (!Flip,Flip)'),
                'App.vt:1:11: use:', 'App.Flip -> Via.Get')
    assert 'App.vt:2:' not in msg

    # The local clause, atom and import alias all bind names in App only.
    app = b'Run ~ => (Flip ~)\nMissing ~ => 0'
    for name in (b'Missing', b'Flip', b'Flag'):
        source = packet(b'Value ~ => ' + name + b' ~', app=app + b'\nTag ~ => Flag', atoms=b'Flag')
        msg = check(goal, source, 'Lib.vt:1:12: unresolved-name', 'App.Flip -> Via.Get')
        assert 'App.vt:2:' not in msg and 'App.vt:3:' not in msg
    msg = check(goal, packet(b'Value ~ => ((!Missing,(Missing)),Missing)'),
                'Lib.vt:1:34: unresolved-name')
    assert 'candidate:' not in msg

    # A requested export may be absent, or promised but not locally bound.
    check(goal, packet(b'Value ~ => 65', 'Unknown'), 'missing-export', 'Via.Get -> Lib.Unknown')
    for source, name in [
        (packet(b'Value ~ => 65', 'Unknown', app + b'\nUnknown ~ => 0'), 'Unknown'),
        (packet(b'Other ~ => 65', app=app + b'\nValue ~ => 0'), 'Value'),
    ]:
        msg = check(goal, source, f'missing-export: no public binding for Lib.{name}',
                    f'Via.Get -> Lib.{name}', 'App.Flip -> Via.Get')
        assert 'App.vt:3:' not in msg

    # A root declaration can provide an export. A group declaration cannot.
    check(goal, packet(b'Tag ~ => !Value', app=b'Run ~ => (65)'),
          expected=b'A' if goal == 'run' else b'65\n')
    msg = check(goal, packet(b'Tag ~ => (!Value)', app=b'Run ~ => !Value'),
                'missing-export', 'Lib.Value', 'Via.Get -> Lib.Value')
    assert 'App.vt:' not in msg
    check(goal, packet(b'Value ~ => 65'), expected=b'A' if goal == 'run' else b'65\n')

    app = b'Run ~ => (Flip ~)\nA ~ => !Blue'
    provider = b'Value ~ => 3\nTag ~ => !Blue'
    check(goal, packet(provider, app=app), expected=b'3\n' if goal == 'interpret' else b'\x03')
    msg = check(goal, packet(provider + b'\nOther ~ => !Blue', app=app),
                'Lib.vt:2:11: duplicate-declaration', 'Lib.vt:3:13: duplicate-declaration')
    assert 'App.vt' not in msg
    msg = check(goal, packet(b'Value ~ => 65', app=b'Run 0 => (65)\nUnused ~ => Run 0'),
                'App.vt:1:1: no-rule: Run', 'App.vt:2:13: candidate: Unused')
    assert 'App.vt:2:13: no-rule:' not in msg

# The provider and the consumer can be in different instances. Joining
# their calls must preserve both import edges and the provider's owner.
cross = packet(b'Value ~ => (65)', app=b'Run x => Read Flip x\nRead (v : _) => (v)')
check('run', cross, expected=b'A')
check('run', cross, 'Lib.vt:1:1: demand-failed:', 'Lib.Value, required by App.Read',
      'App.Flip -> Via.Get', 'Via.Get -> Lib.Value', data=b'x')

# A completed demand transcript carries physical project paths. Diagnose
# the second arm in its original fragment, following both import aliases.
files = {
    b'App/Project.vt': b'Main ~ => (("Run.vt"),"",(("Via","Get","Flip")),"Run")',
    b'Via/Project.vt': b'Main ~ => (~,"",(("Lib","Value","Get")),"Get")',
    b'Lib/Project.vt': b'Main ~ => (("Impl.vt"),"",~,"Value")',
    b'App/Run.vt': b'Run ~ => (Flip ~)',
    b'Lib/Impl.vt': b'Value\n    ~ => 65\n    0 => Missing ~',
}
request = b'\1' + record(b'probe') + record(b'probe ~ => ("App","Run",~)')
while files:
    reply = execute(target('core'), request)
    assert reply.startswith(b'\1') and reply.endswith(b'\0')
    for key in reply[1:-1].split(b'\0'):
        request += record(key) + record(files.pop(key))
check('core', request, 'Lib/Impl.vt:3:10: unresolved-name', 'Via/Project.vt:1:33: import',
      'App/Project.vt:1:40: import', 'App/Run.vt:1:11: use')
check('run', request.replace(b'Missing ~', b'65       '), expected=b'A')


# The combined observations must agree byte for byte with the independent
# ones. The names header does not contribute to source offsets. An owned
# label contains NUL and is followed by two escaped fields.
def compare_views(goal, combined, first, second):
    original = execute(target(goal), first)
    sites = execute(target('origins'), second)
    assert execute(target(goal), combined) == original + b'\0' + sites


plain = b'// skip\r\n\tMain x => Read Produce x\r\n\tRead (v : _) => (v)\n\tProduce ~ => (65)\n\tTag ~ => Flag'
compare_views('symbols', b'\3Flag\n' + plain, b'\2Flag\n' + plain, b'\3' + plain)
project = packet((b'Value 0 => 65 // no final newline', b'Value 1 => 66'))
for compiled in (project, request.replace(b'Missing ~', b'65       ')):
    compare_views('symbols', b'\3' + compiled, b'\2' + compiled, b'\2' + compiled)
missing = swap.replace('s{a => b, b => a}', '(b, a)').encode()
for source in (swap.replace('24', '23').encode(), missing):
    compare_views('widths', b'\4' + source, source, b'\4' + source)

# A successful call and an output rejection do not need source queries.
# A normal failure asks for both observations in one guest.
with patch('diagnose.inspect', wraps=inspect) as queries:
    check('run', joined, expected=b'A')
    check('run', 'Main ~ => (65,007)', 'invalid-output')
    queries.assert_not_called()
    check('run', project, 'First.vt:1:1:', 'Lib.Value')
    queries.assert_called_once_with('symbols', b'\3' + project)
    queries.reset_mock()
    check('interpret', 'Main ~ => (', 'rejected:')
    assert not any(q.args[0] == 'origins' for q in queries.call_args_list)
    queries.reset_mock()
    check('map', missing, 'width-missing')
    assert [q.args[0] for q in queries.call_args_list if q.args[0] != 'symbols'] == ['widths']

# A key can be valid for assembly but unrepresentable in the text index.
# Failure of the last observation must not mask the executed rule.
check('run', packet(b'Value 0 => 65').replace(b'Lib.vt', b'Li\t.vt'), 'no matching clause for Lib.Value')
print('PASS shared rows, labels, field evidence and independent fallback')

# The process interface must not mix diagnostics or host statistics with bytes.
for body, status in [(b'Main ~ => (65)', 0), (b'Main 0 => (65)', 1)]:
    proc = run([sys.executable, '-B', ROOT / 'tool/diagnose.py', 'run'], input=body,
               capture_output=True, timeout=60)
    assert proc.returncode == status, proc.stderr
    assert proc.stdout == (b'A' if not status else b'')
    assert (b'no-rule:' in proc.stderr) if status else not proc.stderr
print('PASS guarded retry, demanded calls, ignored divergence, renamed imports and stderr')

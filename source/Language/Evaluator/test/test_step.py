"""Reconstruct evaluator, coverage and sharing right-hand sides with one Core.Step, leaving calls pending."""
from pathlib import Path
from tempfile import TemporaryDirectory

from support import execute, target
from transcript import inputs


def record(data):
    return b'%d:' % len(data) + data + b','


# Reuse the real Reader, Core and evaluator sources in a private scope.
core = target('core')
files = inputs(core.with_suffix('.src'))
files.update(inputs(target('contact').with_suffix('.src')))
tokens = b'K V P C Label Anon Hash Hit Absent Observe'
files['Probe/Project.vt'] = b'''Main ~ => (Sources ~,Tokens ~,Imports ~,"Main")
Sources ~ => ("Probe.vt",(~,"/Language/Evaluator","Rules.vt"))
Tokens ~ => "%s"
Imports ~ => (
    (("Language","Core"),"Step")
    (("Language","Reader"),"ReadProgram")
    (("Library","Sequence"),"Cat")
    (("Library","Table"),"Find BoundValue")
    (("Library","Exact"),"IfSame")
)''' % tokens
files['Probe/Probe.vt'] = Path(__file__).with_name('Probe.vt').read_bytes()
packet = b'\1' + record(b'probe') + record(b'probe ~ => ("Probe","Main",~)')
packet += b''.join(record(key.encode()) + record(data) for key, data in files.items())
reply = execute(core, packet)
assert reply[:1] == b'\0', reply[:120]

with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'probe.elf'
    image.write_bytes(reply[1:])
    # These are the actual units from the self-compilation transcript.
    # The Reader resolves edits before Step receives the templates.
    for unit, names, count in [
        ('Evaluator/Rules', tokens + b' Find BoundValue IfSame', 38),
        ('Compiler/Align', b'Slots IfSame', 14),
        ('Compiler/Tree/Share', b'Delay Constant Nil Fork Blocks Rev Items Lookup Find Extend IfSame', 13),
    ]:
        source = files[f'Language/{unit}.vt']
        result = execute(image, names + b'\n' + source)
        assert result == b'Y' * count, (unit, result)
        print('PASS Core.Step', unit, len(result))

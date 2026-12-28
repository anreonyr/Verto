"""Reconstruct every shared right-hand side with one Core.Step, leaving calls pending."""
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
    (("Library","Exact"),"IfSame Discharge")
)''' % tokens
files['Probe/Probe.vt'] = Path(__file__).with_name('Probe.vt').read_bytes()
packet = b'\1' + record(b'probe') + record(b'probe ~ => ("Probe","Main",~)')
packet += b''.join(record(key.encode()) + record(data) for key, data in files.items())
reply = execute(core, packet)
assert reply[:1] == b'\0', reply[:120]

with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'probe.elf'
    image.write_bytes(reply[1:])
    names = tokens + b' Find BoundValue IfSame Discharge\n'
    result = execute(image, names + files['Language/Evaluator/Rules.vt'])
    assert result == b'Y' * 41, result
    print('PASS shared RHS construction by Core.Step', len(result))

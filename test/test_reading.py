"""Run the paired examples printed in the reading guide, including its failure cases."""
import re
import sys
from support import ROOT, execute, target
from test_form import inspect

sys.path.append(str(ROOT / 'source/Layout/test'))
from check_cpu import code, run_case


def examples():
    text = (ROOT / 'document/reading.md').read_text()
    return re.findall(r'^~~~verto\n(.*?)^~~~$', text, re.M | re.S)


short, explicit, checked, pair, join, prepend, keys = examples()

# All three spellings read the original operands. Changing the header by
# itself affects only the checked version.
def record(n, a, b):
    return n | (a << 8) | (b << 16)


def swap(x):
    return record(x & 255, x >> 16, x >> 8 & 255)


inputs = [record(n, a, b) for n in range(256) for a, b in
          [(17, 34), (0, 255), (255, 0), (127, 127)]]
assert code(short) == code(explicit)
run_case(short, inputs, edit=swap)
run_case(checked, inputs, edit=lambda x: swap(x) if x & 255 == 3 else x)

# Missing width evidence and a contradictory width must both fail.
for bad in [short.replace('s{a => b, b => a}', '(b, a)'),
            short.replace('[24]', '[23]'), checked.replace('a[8], b[8]', 'a, b')]:
    execute(target('map'), bad.encode(), reject=True)
    code(bad, deny=True)

# The same total length check, this time expressed on ordinary byte trees.
lib = ROOT / 'source/Structure/source'
rules = ''.join((lib / name).read_text() for name in
                ['Tree.vt', 'Description.vt', 'Extent.vt'])
rules += pair + """
Read
    (((**......), (.*...*..), (*...*...))) => 1
    () => 0
    _ => 2
"""
valid = '((**......), (*...*...), (.*...*..))'
invalid = valid.replace('**......', '.*......')
inspect([(f'Read(Record(Encode({valid})))', 1),
         (f'Read(Record(Encode({invalid})))', 0),
         ('Read(Record((**)))', 0),
         ('Read(Record(Encode(((*.......)))))', 0)], rules, target('interpret'))

# The concise and the expanded definitions compile to the identical program.
main = '\nMain xs => Join xs (65)\n'
assert execute(target('core'), (main + join).encode()) == execute(
    target('core'), (main + prepend).encode())
inspect([('Accept(Initial(()))', 1), ('Accept(())', 0),
         ('Accept(Reset(()))', 1)], keys, target('interpret'))

# The vertical prefix expands exactly one level. In particular the second
# token remains a Form constraint on the ticket, not a reference to a Key.
vertical = """
Tags
    !
        Present => 1
        Fail => 0
Outcome #ticket
    1 <= (?
        Present #ticket
        Fail #ticket
    )
Outcome _ _ => 0
"""
expanded = """
Tags !Present => 1
Tags !Fail => 0
Outcome #ticket (?Present,#ticket) => 1
Outcome #ticket (?Fail,#ticket) => 1
Outcome _ _ => 0
"""
cases = [('Tags(Present)', 1), ('Tags(Fail)', 0),
         ('Outcome(*,(Present,*))', 1), ('Outcome(.,(Fail,.))', 1),
         ('Outcome(.,(Present,*))', 0), ('Outcome(*,(Fail,.))', 0)]
for form in (vertical, expanded):
    inspect(cases, form, target('interpret'))
    for expr, expected in [('Tags Present', 1), ('Tags Fail', 0),
                           ('Outcome * (Present,*)', 1), ('Outcome . (Fail,*)', 0)]:
        program = 'Read s[8] => ' + expr + form.replace('=> 1', '=> *').replace(
            '=> 0', '=> .').replace('1 <=', '* <=')
        run_case(program, [0, 255], result=lambda _: expected)
print('PASS guide examples, checked writes, structure recovery, Key identity and distributed prefixes')

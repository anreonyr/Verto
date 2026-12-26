"""Run the paired examples printed in the reading guide, including its failure cases."""
import re
import sys
from support import ROOT, execute, target
from compare_core import inspect

sys.path.append(str(ROOT / 'source/Language/Layout/test'))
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
lib = ROOT / 'source/Library/Structure/source'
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
guide = (ROOT / 'document/syntax.md').read_text().split('## 4. 递归分叉', 1)[1].split('## 5.', 1)[0]
vertical, expanded = [block for block in re.findall(r'^~~~verto\n(.*?)^~~~$', guide, re.M | re.S)
                      if block.startswith("Tags")]
cases = [('Flag(Tags(Present))', 1), ('Flag(Tags(Fail))', 0)]
for tag in ('Present','Fail'):
    for x in '.*':
        for y in '.*':
            cases.append((f'Flag(Outcome({x},({tag},{y})))', int(x == y)))
for form in (vertical, expanded):
    inspect(cases, form, target('interpret'))
for expr, expected in cases:
    images = []
    for form in (vertical, expanded):
        # Return a Bit from Layout. The branch expressions are unchanged.
        program = 'Read s[8] => ' + expr + '\n' + form.replace('=> 1', '=> *').replace('=> 0', '=> .')
        images.append(run_case(program, [0, 255], result=lambda _: expected))
    assert images[0] == images[1]
print('PASS guide examples, checked writes, structure recovery, Key identity and distributed prefixes')

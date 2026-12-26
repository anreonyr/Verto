"""Empty input, a singleton, a constructed tail and a literal byte stay distinct."""
import sys
from compare_core import execute, inspect
from support import ROOT, target

sys.path.append(str(ROOT / 'source/Language/Assembly/test'))
from packets import check, module, project

rules = """
Class
    ~ => 0
    (~) => 1
    ((~)) => 2
    (~,~) => 3
    "~" => 4
    "()" => 5
    _ => 6
"""
inspect([('Class ~', 0), ('Class (~)', 1), ('Class ((~))', 2),
         ('Class (~,~)', 3), ('Class (~ : (~))', 3),
         ('Class ((~) (~))', 3), ('Class "~"', 4), ('Class "()"', 5),
         ('Class .', 6)], rules + '// ~ ()\n', target('interpret'))

inspect([], rules, target('interpret'))
for old in ('()', '( )', '(())', '(\n)', '( // empty\n)'):
    for program in (f'Main {old} => (65)', f'Main ~ => {old}'):
        data = (program + '\n').encode()
        execute(target('interpret'), data, reject=True)
        execute(target('core'), b'\n' + data, reject=True)
    for program in (f'Read s[8] => {old}', f'Read s[8] => Check ~\nCheck {old} => *'):
        execute(target('mixed'), (program + '\n').encode(), reject=True)

# An old call to Shape (~) still runs. It now describes a one-item tree.
library = ROOT / 'source/Library'
shape = (library / 'Structure/source/Tree.vt').read_text()
inspect([('Class Shape ~', 0), ('Class Shape (~)', 1), ('Class Shape ((~))', 2)],
        rules + shape, target('interpret'))

# FlattenBits still accepts the old wrapper, but that changes its result.
# Use the real exported rules with their Cat dependency.
sequence = (library / 'Sequence/source/Operations.vt').read_text()
octets = (library / 'Octets/source/Convert.vt').read_text()
client = """
Run ~ => (First Bytes ~,Fields FlattenBits ~,Fields FlattenBits ((.),(*)),Fields FlattenBits (((.),(*))))
First (0,1,2 : _) => 7
Fields
    ~ => 0
    (.,*) => 1
    ((.),(*)) => 2
"""
imports = project(module('App', 'Run', (('Octets', 'Bytes FlattenBits'),)),
                  module('Octets', 'Bytes FlattenBits', (('Sequence', 'Cat'),)),
                  module('Sequence', 'Cat', atoms='Yes No Same Deeper Less'))
check('Octets input shapes', imports,
      [('App', client), ('Octets', octets), ('Sequence', sequence)], bytes([7, 0, 1, 2]))

print('PASS empty input, singleton, explicit tail, quoted punctuation, old groups and exported shapes')

"""Empty input, a singleton, a constructed tail and a literal byte stay distinct."""
from compare_core import execute, inspect
from support import ROOT, target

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

for old in ('()', '( )', '(())'):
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

print('PASS empty input, singleton, explicit tail, quoted punctuation and old groups')

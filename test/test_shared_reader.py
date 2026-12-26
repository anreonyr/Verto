"""The same declarations and arm bodies pass through both real readers."""
import sys
from support import ROOT, target
from compare_core import execute, inspect

sys.path.append(str(ROOT / 'source/Language/Layout/test'))
from check_cpu import code, run_case


def reject(rule):
    standalone = ('Main () => ()\n' + rule + '\n').encode()
    execute(target('core'), b'\n' + standalone, reject=True)
    execute(target('interpret'), standalone, reject=True)
    code('Read s[8] => *\n' + rule + '\n', deny=True)


for name in ('9', '09', '3A'):
    reject(f'Get () => !{name}')
    reject(f'Test ?{name} => ()')
    reject(f'Test (!{name} : _) => ()')
    reject(f'{name} () => ()')
code('Read s[9] => Check s\nCheck $(?9, _, _) => *\nCheck _ => .\nGet () => !9', deny=True)
run_case('Read s[9] => Check s\nCheck $(9, _, _) => *\nCheck _ => .', [0,511], result=lambda _: 1)
run_case('Read s[9] => Check s\nCheck $(09, _, _) => *\nCheck _ => .', [0,511], result=lambda _: 0)

tags = """
Tags
    !
        Present => 1
        Fail => 0
"""
# Each implicit slot expands to a comma-delimited item. A colon instead
# leaves the final ticket as an unboxed right child.
for first, sep in ((' ', ' '), (', ', ', '), (', ', ' : ')):
    single = ', ' if sep == ' ' else sep
    vertical = f"""
Outcome
    1 <= (?
        Present{first}#ticket{sep}#ticket
        Fail{first}#ticket{sep}#ticket
    )
Outcome _ => 0
"""
    inline = f"""
Outcome (?Present, #ticket{single}#ticket) => 1
Outcome (?Fail, #ticket{single}#ticket) => 1
Outcome _ => 0
"""
    expected = []
    for name in ('Present','Fail'):
        for a in '.*':
            for b in '.*':
                expected.append((f'Outcome({name}, {a}{single}{b})', int(a == b)))
    for form in (vertical, inline):
        inspect(expected, tags + form, target('interpret'))
    for name in ('Present','Fail'):
        entry = f'Read s[8] :: [x[1], y[1]] => Outcome ({name}, x{single}y)\n'
        images = []
        for form in (vertical, inline):
            layout = (tags + form).replace('=> 1', '=> *').replace('=> 0', '=> .').replace('1 <=','* <=')
            images.append(run_case(entry + layout, range(256), result=lambda n: (n & 3) in (0,3)))
        assert images[0] == images[1]
for sep in (' : : ', ' : , ', ',, '):
    reject(tags + 'Test (?\n    Present' + sep + 'x\n) => x')
print('PASS shared declaration rules and implicit, comma and colon arm slots')

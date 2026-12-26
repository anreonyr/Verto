"""Use the same Key on either side of a rule and across a fork."""
import sys
from support import ROOT, target
from compare_core import inspect, execute

sys.path.append(str(ROOT / 'source/Language/Layout/test'))
from check_cpu import code, run_case

# With ? omitted a name captures anything, even if Free is visible.
# The forward reference in Reset must retain the original declaration.
shared = """
Reset _ => Free
Initial () => !Free
Other () => !Busy
IsFree
    x :: ?Free => Again x
    _ => 0
Again ?Free => 1
Local () => (Free : !Free)
First (x : _) => IsFree x
Equal
    (#x : #x) => 1
    _ => 0
Fork !Shared
    . => 0
    * => 1
"""
rules = shared + """
Catch Free => 1
Branch
    !
        Left => 1
        Right => 0
SameText
    "'!?`" => 1 // '!?\x60
    _ => 0
"""
cases = [('IsFree(Initial(()))', 1), ('IsFree(Other(()))', 0),
         ('IsFree(Reset(Busy))', 1), ('Catch(Busy)', 1),
         ('Branch(Left)', 1), ('Branch(Right)', 0),
         ('First(Local(()))', 0), ('Equal(Local(()))', 1),
         ('Fork(Shared,.)', 0), ('Fork(Shared,*)', 1),
         ('SameText(())', 0), ('SameText("\x27!?\x60")', 1)]
inspect(cases, rules, target('interpret'))

# Exercise a declaration, fixed pattern, and ordinary data in Layout too.
entry = 'Read s[8] => '
layout = shared.replace('=> 0', '=> .').replace('=> 1', '=> *')
for expr, expected in (('IsFree Initial(())', 1), ('IsFree Other(())', 0),
                       ('IsFree Reset(Busy)', 1), ('First Local(())', 0),
                       ('Equal Local(())', 1), ('Fork Shared .', 0), ('Fork Shared *', 1)):
    run_case(entry + expr + layout, [0, 255], result=lambda _: expected)

for bad in ['Test \x27Free => ()', 'Test _ => \x60Free', 'Test ?Missing => ()',
            'Test ! => ()', 'Test ? => ()', 'Test _ => ?Test', 'Test (!Tag,!Tag) => ()']:
    src = 'Main () => ()\n' + bad + '\n'
    execute(target('core'), ('\n' + src).encode(), reject=True)
    execute(target('interpret'), src.encode(), reject=True)
    code(entry + '*\n' + bad + '\n', deny=True)
print('PASS Key declaration, fixed match, bare capture, fork, literal, and invalid prefixes')

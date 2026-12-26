"""Grouping cannot discover a rule by spelling. The input tree preserves every group."""
import sys
from support import ROOT, execute, target
from core_helpers import compile_source, check

sys.path.append(str(ROOT / 'source/Language/Layout/test'))
from check_cpu import code, run_case

# The very same binding has a visible effect only at an explicit call.
cat = '\nCat (x,y) => {}\n'
body = cat + 'Join (a,b) => b\n'
main = 'Main () => Cat ((65),(66))'
entry = 'Read s[8] => Cat ((*),(.))'
for expr in ('Join x y', '(x y)', '(x ())', '(x (y))', '((*) x y)', '(Join(x,y) x)'):
    src = main + body.format(expr)
    compile_source(src, reject=True)
    execute(target('interpret'), src.encode(), reject=True)
    code(entry + body.format(expr), deny=True)
for expr in ('Join (x,y)', 'Join(x,y)'):
    src = main + body.format(expr)
    check(src, b'', b'B')
    assert execute(target('interpret'), src.encode()) == b'66\n'
    run_case(entry + body.format(expr), (0, 255), result=lambda _: 0)

# A single open right child is still legal. A closed prefix needs no Join.
for expr in ('((*) y)', '(* : y)'):
    for rules in (cat, body):
        assert code(entry + rules.format(expr)) == code('Read s[8] => (*.)')
        src = main + rules.format(expr.replace('*', '65'))
        check(src, b'', b'AB')
        assert execute(target('interpret'), src.encode()) == b'65\n66\n'
print('PASS explicit dynamic concatenation and static prefixes in both readers')

for call in ('F . *', 'F .*'):
    src = f'Main () => {call}\nF (x,y) => (2)\n'
    compile_source(src, reject=True)
    execute(target('interpret'), src.encode(), reject=True)
    code(f'Read s[8] => {call}\nF (x,y) => *\n', deny=True)

groups = (('F(.,*)', 'F( . , * )', 'F (.,*)', 'F\t(.,*)'),
          ('F ((.,*))', 'F((.,*))', 'F\t((.,*))'))
images = []
for forms, answer in zip(groups, (2, 1)):
    group = []
    for call in forms:
        src = f'Main () => {call}\nF (x,y) => (2)\nF ((x,y)) => (1)\n'
        layout = f'Read s[8] => {call}\nF (x,y) => *\nF ((x,y)) => .\n'
        assert execute(target('interpret'), src.encode()) == f'{answer}\n'.encode()
        check(src, b'', bytes([answer]))
        group.append((compile_source(src), run_case(layout, (0,255), result=lambda _: answer - 1)))
    assert len(set(group)) == 1
    images.append(group[0])
assert all(a != b for a, b in zip(*images))
print('PASS one nested pair versus a flat pair in both readers')

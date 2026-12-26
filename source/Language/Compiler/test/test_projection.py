"""Calls on the left return ordinary patterns. Keep the original occurrence."""
from core_helpers import check, compile_source
from support import execute, target

program = """Main () => (
    Twice ((65),(65))
    Twice (65,66)
    Twice (65)
    Empty ((),())
    Pick ((65),(66))
    Keep ((65),(66))
    Any ()
    Repeat((65,66),65)
    Repeat((65,66),67)
    Tails((65,66),(67,66))
    Tails((65,66),(65,67))
    TailAndForm((65,66,67),(66,67))
    TailAndForm((65,66),66)
)
Twice
    #(x,x) => x
    _ => 78
Empty #() => 69
Pick #(_,y) => y
Keep a :: #(_,_) => Inspect a
Inspect
    ((65),(66)) => 75
    _ => 78
Any #_ => 89
Repeat
    (#(x,_),#x) => 82
    (_,_) => 78
Tails
    (#(_ : t),#(_ : t)) => One t
    (_,_) => 78
One
    (_) => 89
    _ => 78
TailAndForm
    (#(_ : t),#t) => 89
    (_,_) => 78
"""
expected = b'ANNEBKYRNYNYN'
check(program, b'', expected)
assert bytes(map(int, execute(target('interpret'), program.encode()).splitlines())) == expected
for bad in ('Main #(a,b) => a', 'Main (#(x,_),x) => x', 'Main s :: #(a,b) => s{a => b}'):
    compile_source(bad, reject=True)
print('PASS ordinary Form patterns, repeated binding, fallback, original structure and invalid edits')

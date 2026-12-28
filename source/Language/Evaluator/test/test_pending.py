"""Compare direct selection with the same requests routed through Core.Settle."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from support import ROOT, execute, target


language = ROOT / 'source/Language'
compiler = language / 'Compiler/source'
library = ROOT / 'source/Library'
core = (Path(__file__).with_name('Pure.vt').read_text()
        + (language / 'Core/source/Rewrite.vt').read_text())
pending = Path(__file__).with_name('Pending.vt').read_text()
rules = '\n'.join(p.read_text() for p in [
    language / 'Evaluator/source/Rules.vt', library / 'Table/source/Lookup.vt',
    library / 'Table/source/Rows.vt', library / 'Exact/source/Compare.vt',
])
tokens = 'K P V Anon Label C Hash Hit Absent Yes No '
helpers = """
Bomb 0 => ~
Empty ~ => (65)
First ((key,_) : _) => (key)
Value (?Hit,x) => (x)
Missing ?Absent => (65)
EmptyValue (?Hit,~) => (66)
Left (~,_) => (65)
Right (_,~) => (66)
Spelling ((a)) => (a)

All
    (~,_) => ~
    ((row : rows),items) => Each (row,items,All(rows,items))
Each
    (_,~,tail) => tail
    (row,(ys : more),tail) => (Score Cover((row),Bomb ~,ys) : Each(row,more,tail))
Score
    ~ => 65
    (_) => 66
    (_,_) => 67
Saved (xs) => xs
Body (x,_) => x
Checks ((((?EqualTest,_,_))) : _) => (65)
Name ((~,(?K,x),_) : _) => (x)
"""


def check(local, names, cases):
    entries = ''.join(f'Main ({i}) => {body}\n' for i, (body, _) in enumerate(cases))
    for mode, implementation in [('direct', ''), ('row', pending), ('core', core + pending)]:
        source = '\n'.join([tokens + names, entries, local, implementation, compiler_rules, rules])
        with TemporaryDirectory() as tmp:
            image = Path(tmp) / 'pending.elf'
            image.write_bytes(execute(target('core'), source.encode()))
            for i, (body, expected) in enumerate(cases):
                out = execute(image, bytes([i]), reject=expected is None)
                assert out == (expected or b''), (body, mode, out[:48])


def coverage(row, items):
    if items[:len(row)] == row:
        return 1
    rest = iter(items)
    return 2 if all(x in rest for x in row) else 3


words = [w for n in range(4) for w in product('12', repeat=n)]
terms = ','.join('(' + ','.join(w) + ')' if w else '~' for w in words)
matrix = bytes(64 + coverage(x, y) for x, y in product(words, repeat=2))
compiler_rules = '\n'.join(p.read_text() for p in [
    compiler / 'Index/Inputs.vt', compiler / 'Align.vt',
])
cases = [
    ('Choose((Bomb ~ : Bomb ~),(65),Bomb ~)', b'A'),
    ('Choose(~,Bomb ~,(66))', b'B'),
    ('Choose(Bomb ~,(65),(66))', None),
    (f'All (({terms}),({terms}))', matrix),
    # A gap returns the original tests, not the unexamined suffix.
    ('(Score Cover(((1,2),(1)),Bomb ~,(1,9,2)))', b'B'),
    ('(Score Cover(((1,3),(1,2)),Bomb ~,(1,2)))', b'A'),
    ('(Score Cover(((1,3)),Bomb ~,(0,1,2)))', b'C'),
    ('(Score Cover(((1)),Bomb ~,(0,1 : Bomb ~)))', b'B'),
    ('(Score Cover(((Bomb ~)),Bomb ~,~))', b'C'),
    ('(Score Cover(((((1),2))),Bomb ~,((1,(2)))))', b'C'),
    ('Saved Cover(((1,2)),Bomb ~,(9,1,2))', bytes([9, 1, 2])),
    ('Body Cover(((1,3)),(68),(1,9,2))', b'D'),
    ('Empty Cover(((1) : Bomb ~),Bomb ~,(1 : Bomb ~))', b'A'),
    ('Empty Cover(((1,2)),Bomb ~,(1 : Bomb ~))', None),
    ('Empty Facts(Bomb ~,~)', b'A'),
    ('Empty Facts(K(Bomb ~),(Bomb ~,Bomb ~))', b'A'),
    ('Empty Facts(P(Bomb ~,Bomb ~),(Bomb ~))', b'A'),
    ('Left Facts(P(K(2),Bomb ~),(((1)),((3))))', b'A'),
    ('Right Facts(P(Bomb ~,K(2)),(((1)),((3))))', b'B'),
    ('Spelling Facts(K((65)),((65)))', b'A'),
    ('Empty Facts(K(Bomb ~),((1)))', None),
    # A reached test owns the failed row. A miss without a test can advance.
    ('Checks Select(((P(K(1),~),Bomb ~) : Bomb ~),(Arg,~,((1))))', b'A'),
    ('Name Select(((P(Anon,~),Bomb ~),(Anon,K(66))),(Arg,~,((1))))', b'B'),
    # Exhaustion supplies no value position. A present empty field is a hit.
    ('Missing Seek ((Bomb ~))', b'A'),
    ('EmptyValue Seek ((2),(1,Bomb ~),(2,~) : Bomb ~)', b'B'),
    ('First Seek ((65,Bomb ~))', b'A'),
    ('Value Seek ((2),(1,Bomb ~),(2,65) : Bomb ~)', b'A'),
    ('First Seek ((2,(1,Bomb ~)),(65,Bomb ~) : Bomb ~)', b'A'),
    ('Value Seek ((2),(1,Bomb ~) : Bomb ~)', None),
    ('Value Find(1,((2,~),(1,66)))', b'B'),
    ('Value Find(1,((2,~),(1,66) : Bomb ~))', b'B'),
    ('Value Find(1,((2,~),(1,Bomb ~)))', None),
]
check(helpers + (compiler / 'Tree/Specialize.vt').read_text(),
      'Arg Bare Constant Encode EqualTest Guard Jump Open PairTest RefA RefB Reject',
      cases)

# Give Layout an unresolved question, with a rejecting body and no usable tail.
layout = (language / 'Layout/source/Execution/Apply.vt').read_text()
check("""
Bomb 0 => ~
MatchSpecial ((?Ask,test),_,_) => Ask (test)
Question (?Ask,test) => (test)
""" + layout, 'Ask Bare Bit Cat Cell CommonValue Drop Fixed Image Literal Open Rewrite Suffix '
             'Total Whole Observe Same', [
    ('Question Try((~,~),((Ask(65),Bomb ~) : Bomb ~),Bomb ~)', b'A'),
])
print('PASS specialized and Core choices, 225 coverage pairs and ordered failures')

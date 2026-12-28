"""Compare direct selection with the same requests routed through Core.Settle."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from positions import adapter, packed, pure
from support import ROOT, execute, target


language = ROOT / 'source/Language'
compiler = language / 'Compiler/source'
library = ROOT / 'source/Library'
core = packed + adapter() + pure + (language / 'Core/source/Rewrite.vt').read_text()
pending = Path(__file__).with_name('Pending.vt').read_text()
rules = '\n'.join(p.read_text() for p in [
    language / 'Evaluator/source/Rules.vt', library / 'Table/source/Lookup.vt',
    library / 'Table/source/Rows.vt', library / 'Exact/source/Compare.vt',
])
tokens = 'K P V Anon Label C Hash Hit Absent Ask Yes No '
helpers = """
Bomb 0 => ~
Empty ~ => (65)
FirstKeyOf ((key,_) : _) => (key)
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
                try:
                    out = execute(image, bytes([i]), reject=expected is None)
                except AssertionError as error:
                    raise AssertionError((mode, body)) from error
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
    # A gap still owes the current item. Do not inspect its tail on a miss.
    ('(Score Cover(((1 : Bomb ~)),Bomb ~,(0)))', b'C'),
    ('(Score Cover(((1 : Bomb ~)),Bomb ~,(1)))', None),
    ('(Score Cover((~),Bomb ~,Bomb ~))', b'A'),
    # A different head leaves both tails suspended. Equal heads demand them.
    ('(Score Cover((((1 : Bomb ~))),Bomb ~,((2 : Bomb ~))))', b'C'),
    ('(Score Cover((((1 : Bomb ~))),Bomb ~,((1 : ~))))', None),
    ('(Score Cover((((1 : ~))),Bomb ~,((1 : Bomb ~))))', None),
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
    ('FirstKeyOf Seek ((65,Bomb ~))', b'A'),
    ('Value Seek ((2),(1,Bomb ~),(2,65) : Bomb ~)', b'A'),
    ('FirstKeyOf Seek ((2,(1,Bomb ~)),(65,Bomb ~) : Bomb ~)', b'A'),
    ('Value Seek ((2),(1,Bomb ~) : Bomb ~)', None),
    ('Value Find(1,((2,~),(1,66)))', b'B'),
    ('Value Find(1,((2,~),(1,66) : Bomb ~))', b'B'),
    ('Value Find(1,((2,~),(1,Bomb ~)))', None),
]
check(helpers + (compiler / 'Tree/Specialize.vt').read_text(),
      'Arg Bare Constant Encode EqualTest Guard Jump Open PairTest RefA RefB Reject',
      cases)

# Compile the ordinary Match and CompareBound without the compiler's
# symbolic-argument overrides. Observe the first alias or the newly kept row.
share = (compiler / 'Tree/Share.vt').read_text() + (compiler / 'Index/Names.vt').read_text()
check("""
Bomb 0 => ~
Missing ?Absent => (65)
HeadBody (?Hit,_,x) => (x)
Kept (_) => (65)
KeptPair (_,_) => (65)
Front (x : _) => (x)
Back (_ : xs) => xs
Empty ~ => (65)
Visible
    ((x,y),_,_) => (x,y)
    (x,y) => (x,y)
Bindings ((facts,((key,item) : _))) => (facts,key,item)
Rev rows => rows
Blocks
    (((name,_) : _),((key,names) : _)) => (name,key : names)
    (~,((key,_) : _)) => (key)
    (((name,_) : _),~) => (name)
TryGroup (term,group) => Reuse (group,(1,group),(~,~,~,~),(65,term))
EnterGroup (term,group) => InternTerm (group,1,(65,term),(~,~,~,~))
""" + share, 'Delay Constant Nil Fork Observe', [
    # On a mismatch the original comparison pair still occupies the first slot.
    ('Visible Discharge((1,2),Bomb ~,Bomb ~)', bytes([1, 2])),
    ('Visible Discharge((~,~),65,66)', b'AB'),
    ('Visible Discharge((Bomb ~,1),65,66)', None),
    ('Visible Discharge((1,Bomb ~),65,66)', None),
    # A malformed public request must not accidentally expose a valid suffix.
    ('IfSame((1,1),(65))', None),
    ('IfSame((1,2),(65),(66),Bomb ~)', None),
    ('IfSame((1,1,1),(65),(66))', None),
    ('KeptPair Discharge((1,1),Bomb ~,Bomb ~)', b'A'),
    ('Visible Discharge((1,2,3),65,66)', None),
    ('Visible Discharge((1,1),65,66,67)', None),
    ('Visible Discharge((1,2),65,66,67)', None),
    ('Contract((1,1),65,~,~)', None),
    ('Contract((1,2),65,~,~)', None),
    # Keep the retry untouched or replace exactly its first two positions.
    ('Contract((1,2),Bomb ~,(65,66,67))', b'ABC'),
    ('Contract((1,1),65,(Bomb ~,Bomb ~,66,67))', b'ABC'),
    ('Contract((~,~),65,~)', b'A'),
    ('Empty Contract((1,2),Bomb ~,~)', b'A'),
    ('Kept Contract((1,1),Bomb ~,~)', b'A'),
    ('Contract((1,2),Bomb ~,(65))', b'A'),
    ('Contract((1,1),65,(66))', None),
    ('Contract((Bomb ~,1),65,~)', None),
    ('Contract((1,Bomb ~),65,~)', None),
    # Check the required spine before returning even a partial result.
    ('Front Contract((1,1),65,(66))', None),
    ('Front Contract((1,1),65,(66 : Bomb ~))', None),
    ('Front Contract((1,1),65,(Bomb ~,Bomb ~ : Bomb ~))', b'A'),
    ('Front Contract((1,2),Bomb ~,(65 : Bomb ~))', b'A'),
    ('Back Contract((1,1),Bomb ~,(Bomb ~,Bomb ~,66))', b'B'),
    ('Kept Contract((1,1),~,~)', b'A'),
    ('Empty IfSame((1,2),Bomb ~,~)', b'A'),
    ('Empty IfSame((1,1),~,Bomb ~)', b'A'),
    ('IfSame((1,1),Bomb ~,(65))', None),
    ('IfSame((1,2),(65),Bomb ~)', None),
    # Name lookup stops at the first hit. Its fields can stay suspended.
    ('Missing FirstHead(Bomb ~,~)', b'A'),
    ('HeadBody FirstHead(1,((P(K(1),Bomb ~),65),(P(K(1),Bomb ~),66)))', b'A'),
    ('HeadBody FirstHead(1,((P(K(2),Bomb ~),Bomb ~),(P(K(1),Bomb ~),65) : Bomb ~))', b'A'),
    ('Missing FirstHead(1,((P(K(2),Bomb ~),Bomb ~)))', b'A'),
    ('Missing FirstHead(1,((P(K(2),Bomb ~),Bomb ~) : Bomb ~))', None),
    ('Kept Match(K(1),K(1),Bomb ~)', b'A'),
    ('Empty Match(K(1),K(2),Bomb ~)', b'A'),
    ('Kept CompareBound((1,~),Bomb ~,(1,~),Bomb ~)', b'A'),
    ('Empty CompareBound((1 : Bomb ~),Bomb ~,(2 : Bomb ~),Bomb ~)', b'A'),
    ('Kept CompareBound((1 : Bomb ~),Bomb ~,(1 : ~),Bomb ~)', None),
    # A local edit keeps values in the untouched positions. The alias
    # list is read from the old state before the new entry shadows it.
    ('Bindings BindName(66,67,(65,Bomb ~))', b'ABC'),
    ('InternTerm(~,(65,Bomb ~),(~,Bomb ~,~,((66,(67)))))', b'ABC'),
    ('Reuse(~,(Bomb ~,Bomb ~),(~,Bomb ~,~,((66,(67)))),(65,Bomb ~))', b'ABC'),
    ('Reuse(((66,1) : Bomb ~),(Bomb ~,Bomb ~),'
     '(~,Bomb ~,((65,Bomb ~)),((66,(68)))),(67,1))', b'ABCD'),
    # Exhaustion may keep a row without demanding the bucket key or group.
    ('Reuse (~,(Bomb ~,Bomb ~),(~,~,~,~),(65,Bomb ~))', b'A'),
    # InternTerm checks for a singleton before entering the group. Reuse
    # can stop on its first hit without even opening the remaining spine.
    ('EnterGroup(1,((66,1) : Bomb ~))', None),
    ('EnterGroup(1,((66,1),Bomb ~))', b'B'),
    ('EnterGroup(1,((66,2),(67,1)))', b'C'),
    ('TryGroup(1,((66,1) : Bomb ~))', b'B'),
    ('TryGroup(1,((67,2),(66,1),(68,1)))', b'B'),
    ('TryGroup(1,((67,2) : Bomb ~))', None),
    ('TryGroup((1 : Bomb ~),((67,(2 : Bomb ~))))', b'A'),
    ('TryGroup((1 : Bomb ~),((67,(1 : ~))))', None),
    ('TryGroup(((1),2),((67,(1,(2)))))', b'A'),
])

# Give Layout an unresolved question, with a rejecting body and no usable tail.
layout = (language / 'Layout/source/Execution/Apply.vt').read_text()
check("""
Bomb 0 => ~
MatchSpecial ((?Ask,test),_,_) => Ask (test)
Question (?Ask,test) => (test)
""" + layout, 'Bare Bit Cat Cell CommonValue Drop Fixed Image Literal Open Rewrite Suffix '
             'Total Whole Observe Same', [
    ('Question Try((~,~),((Ask(65),Bomb ~) : Bomb ~),Bomb ~)', b'A'),
])
print('PASS 225 coverage pairs, residual comparisons, reuse and ordered failures')

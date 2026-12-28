"""Observe actual table and linker rules, including tails that must stay suspended."""
from pathlib import Path
from tempfile import TemporaryDirectory

from support import ROOT, execute, target


table = ROOT / 'source/Library/Table/source'
compiler = ROOT / 'source/Language/Compiler/source'
rules = '\n'.join(p.read_text() for p in [
    ROOT / 'source/Library/Exact/source/Compare.vt',
    table / 'Lookup.vt', table / 'Rows.vt',
    compiler / 'Index/Names.vt', compiler / 'Image/LinkImage.vt',
])
# Unused packet and image dependencies are data in this private scope.
external = ('Yes No Hit Absent Address Aligned Assemble Bytes Cat EqualityPC FailurePC FormPC '
            'GetByte GetSymbol Kernel Label Literal Packets Prefix Reject Requests')
helpers = """
Bomb 0 => ~
AbsentOnly ?Absent => (65)
Present (?Hit,_) => (65)
First ((key,_) : _) => (key)
Value (?Hit,x) => (x)
Slot (_,_,n,_) => (n)
Again ((_,_,_,scope),key) => Located (~,key,scope)
Start xs => Located (~,(65),Positions xs)
Revisit xs => Again (Again(Start xs,(66)),(65))
"""

cases = [
    # A row must have a head before comparing keys. Compare before
    # examining its remaining fields, and never open an unused value.
    ('AbsentOnly Find(Bomb ~,~)', b'A'),
    ('AbsentOnly Find(Bomb ~,(~))', b'A'),
    ('AbsentOnly Find(Bomb ~,((1)))', None),
    ('AbsentOnly Find(2,((1 : Bomb ~)))', b'A'),
    ('AbsentOnly Find(1,((1 : Bomb ~)))', None),
    ('Present Find(1,((1,Bomb ~) : Bomb ~))', b'A'),
    ('Value Find(1,((1,2,3),(1,65),(1,66)))', b'A'),
    ('Present Find((1,Bomb ~),(((2,3),1)))', None),
    ('Present Find(1,((1,Bomb ~ : Bomb ~)))', None),
    ('First Put(65,Bomb ~,~)', b'A'),
    ('First Put(65,1,((65,1)))', None),
    # The first byte narrows a search. Only a complete key decides it.
    ('AbsentOnly Lookup(Bomb ~,~)', b'A'),
    ('Value Lookup((65,2),Insert((65,2),66,Insert((65,1),65,~)))', b'B'),
    ('Value Lookup((255,65),Insert((255,65),66,Insert((65),65,~)))', b'B'),
    ('Value Lookup((253,1,0,65),Insert((253,2,0,65),66,Insert((253,1,0,65),65,~)))', b'A'),
    ('First Extend(((2),Bomb ~),((65,1) : Bomb ~))', b'A'),
    ('Value Lookup((65),Extend(((65),66),((65,Bomb ~) : Bomb ~)))', b'B'),
    ('First Insert((65),1,((65,(((65),1)))))', b'A'),
    ('Present Lookup((65),Insert((65),1,((65,(((65),1))))))', None),
    ('Value Lookup((65),Extend(((65),65),Insert((65),66,~)))', b'A'),
    # A byte bypasses the index. A hit bypasses the unclaimed suffix.
    ('Slot Located(65,Bomb ~,Bomb ~)', b'A'),
    ('Slot Start(65 : Bomb ~)', b'A'),
    ('Slot Again(Start(65 : Bomb ~),(65))', b'A'),
    ('Slot Again(Start(65 : Bomb ~),(66))', None),
    ('Slot Again(Again(Start(65,66),(65)),(66))', b'B'),
    ('Slot Revisit(65,66)', b'A'),
    ('Slot Revisit(65,66 : Bomb ~)', b'A'),
    ('Slot Again(Revisit(65,66 : Bomb ~),(67))', None),
    ('Slot Again(Revisit(65,66,67),(67))', b'C'),
    ('Slot Again(Again(Start(65,66),(66)),(67))', None),
]
program = ''.join(f'Main ({i}) => {body}\n' for i, (body, _) in enumerate(cases))
with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'bindings.elf'
    source = external + '\n' + program + helpers + rules
    image.write_bytes(execute(target('core'), source.encode()))
    for i, (body, expected) in enumerate(cases):
        result = execute(image, bytes([i]), reject=expected is None)
        assert result == (expected or b''), (body, result)
print('PASS table and symbol observations', len(cases))

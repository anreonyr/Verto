"""Pass generated clauses directly to the Core evaluator, without a Layout run time."""
from pathlib import Path
from tempfile import TemporaryDirectory

from support import ROOT, execute, target

modules = ('Layout/source/Selector.vt', 'Evaluator/source/Match.vt',
           'Evaluator/source/Evaluate.vt', 'Evaluator/source/Apply.vt',
           'Exact/source/Compare.vt', 'Table/source/Lookup.vt')
source = '''K V P C Label Anon Yes No Hash Hit Absent Matched Missing Group Fixed Cell Pad Open Compile Public
Main () => (
    Check(Fields(Pad),Digits(()),((0,1,2),(8,9,10,11,12,13,14,15)))
    Check(Fields(Open),Digits(()),((0,1,2),(3,4,5,6,7),(8,9,10,11,12,13,14,15)))
    Check(Field((),Two(()),Group((Field((),Two(()),Pad)))),(42,43),())
    Check(Nested(()),(20,21,22,23),((20,21),23))
    Check(Product(()),(30,31,32),((30,31),32))
)
Check tree xs expected => Run Selector(tree) Encode(xs) expected
Run rule :: ((),lhs,rhs) args expected
    => Result Plain(lhs) Plain(rhs) SameTree(Decode(Execute((rule),(),args)),expected)
Plain
    () => ()
    ('V,_) => ()
    ('P,x,y) => Both Plain(x) Plain(y)
Both () () => ()
Result
    () () 'Yes => 89
    () () 'No => 78
Encode
    () => ()
    ((x) xs) => P K((x)) Encode(xs)
Decode
    () => ()
    ('K,(x)) => x
    ('P,a,b) => ((Decode(a)) Decode(b))

Digits () => (0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15)
One () => (())
Two () => ((),())
Three () => ((),(),())
Eight () => ((),(),(),(),(),(),(),())
Field p w body => ((),p,w,(One(()),One(())),body)
Count
    () => ()
    ((_) more) => ((()) Count(more))
Fields middle => Field () Count(Digits(())) Group((
    Field((),Three(()),Open)
    Field(Three(()),((),(),(),(),()),middle)
    Field(Eight(()),Eight(()),Open)
))
Nested () => Field () ((),(),(),()) Group((
    Field((),Three(()),Group((Field((),One(()),Open),Field(One(()),One(()),Open))))
    Field(Three(()),One(()),Open)
))
Product () => Field Two(()) Three(()) Fixed(Three(()),PairTree(()))
PairTree () => P Fixed(Two(()),SpanTree(Two(()))) Fixed(One(()),P(Fixed(One(()),Cell),Fixed((),())))
'''
with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'selector.elf'
    src = source + '\n'.join((ROOT / 'source' / part).read_text() for part in modules)
    image.write_bytes(execute(target('core'), src.encode()))
    actual = execute(image)
    assert actual == b'YYYYY', actual
print('PASS generated selectors run directly in Core for padding, anonymous bits, nested and fixed products')

"""The right child is an arbitrary tree. A byte stream still needs a proper tail."""
from pathlib import Path
from tempfile import TemporaryDirectory

from core_helpers import check, compile_source, execute
from support import target
from compare_core import inspect

rules = """
Right (_ : y) => y
Swap (a : b) => (b : a)
SwapFirst (a, b : rest) => (b, a : rest)
Mark
    . => 1
    (.) => 2
    ~ => 3
    ((., *) : *) => 4
    (., *, *) => 5
    (* : .) => 6
    (*, .) => 7
    ((.), .) => 8
    _ => 0
Same
    (#v,#v) => 9
    (_,_) => 0
Change x :: (a : b) => x{a => b}
"""
tests = [
    ('Mark Right (* : .)', 1), ('Mark Right (*, .)', 2),
    ('Mark Right (~ : ~)', 3), ('Mark Swap (*, ., *)', 4),
    ('Mark SwapFirst (*, ., *)', 5), ('Mark Swap Swap (* : .)', 6),
    ('Mark Swap Swap (*, .)', 7), ('Mark Change (* : (.))', 8),
    ('Same ((* : .),(*, .))', 9), ('Mark (*,. : ~)', 7),
]
inspect(tests, rules, target('interpret'))
for bad in [':', ': x', 'x :', 'x : y : z', 'x, : y', 'x : y,z', 'x : ,y',
            'x : y z', 'x,,y : z']:
    compile_source('Main (' + bad + ') => ~', reject=True)
    compile_source('Main (x,y,z) => (' + bad + ')', reject=True)
with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'bytes'
    for body in ('(65 : 66)', '(65,(*))', '(65,~)', '(65,66 : Tail ~)'):
        image.write_bytes(compile_source(f'Main ~ => {body}\nTail ~ => 67'))
        result = execute(image, b'')
        assert (result.returncode, result.stdout) == (1, b''), body
print('PASS explicit tails, structural paths, shared content, byte output boundary')

# Every empty branch contributes zero bits. It still occupies its own
# occurrence and may independently be selected as the replacement target.
rules += """
EditLeft p :: (a : b) => p{a => *}
EditRight p :: (a : b) => p{b => *}
Locate
    (* : ~) => 11
    (~ : *) => 12
    (* : .) => 13
    ((*) : .) => 14
    _ => 0
Append
    (~,ys) => ys
    ((x : xs),ys) => (x : Append (xs,ys))
"""
inspect([('Locate EditLeft (~)', 11), ('Locate EditRight (~)', 12),
         ('Locate Append ((*),.)', 13), ('Locate Append (((*)),.)', 14),
         ('Locate Right ((~) : (* : .))', 13)], rules, target('interpret'))
print('PASS distinct empty occurrences at a single offset and non-list Append tails')

# An explicit tail belongs to the single input tree in either spelling.
pair = 'Main xs => F(xs : xs)\nF (h : t) => (65 : t)'
assert compile_source(pair) == compile_source(pair.replace('F(', 'F ('))
check(pair, b'BC', b'ABC')
compile_source('Main xs => F(xs : xs : xs)\nF _ => ~', reject=True)

"""The interpreter and the native compiler consume the same patterns and inputs."""
from itertools import permutations, product
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

from support import BUILD, target
TEST = Path(__file__).parent / 'examples'
assert __debug__

def execute(image, data, reject=False):
    p = run([BUILD / 'run', image], input=data, capture_output=True, timeout=180)
    assert p.returncode == int(reject) and (not reject or not p.stdout), (
        image, data[:200], p.stdout[:60], p.stderr[-500:])
    return p.stdout

def inspect(cases, helper, interpreter):
    src = ('Main () => (' + ','.join(expr for expr, _ in cases) + ')\n' + helper).encode()
    expected = bytes(want for _, want in cases)
    with TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'suite.elf'
        exe.write_bytes(execute(target('core'), b'\n' + src))
        actual = execute(exe, b'')
    interpreted = bytes(map(int, execute(interpreter, src).splitlines()))
    for results in (actual, interpreted):
        assert len(results) == len(cases), (len(results), len(cases))
        assert results == expected, [(expr, got, want) for (expr, want), got in zip(cases, results) if got != want][:10]
    return len(cases)

def main():
    BUILD.mkdir(exist_ok=True)
    interpreter = target('interpret')
    helper = (TEST / 'Forms.vt').read_text()
    a, b, c = '(*...)', '((*.),(..))', '((*.),.,.)'
    cases = [(f'Three({x},{y},{z})', {a:52,b:50,c:51}[y]) for x,y,z in permutations([a,b,c])]
    cases += [(f'Three({x},{y},{z})', 78) for x,y,z in permutations([a,b,'(.*..)'])]
    cases += [('Shape(Form((())))',0), ('Shape(Form((*,())))',1),
              ('Shape(Form((19)))',5), ('Shape(Form(((*.),(..))))',4),
              ('Atom(( * ))',78), ('Atom(Form((*)))',89),
              (f'BoundaryTest({a})',52), (f'BoundaryTest({b})',50),
              ('KeepRows(((*.),(..)),((*),(...)))',78),
              ('Same(((*.),(..)),((*),(...)))',89),
              ('Edit(((*...),((*.),(..))))',89),
              ('Same("A",(*.....*.))',89), ('Same("A",(.*....*.))',78)]
    count = inspect(cases, helper, interpreter)
    # An independent list of leaf sequences. Include ordering, empty slots,
    # prefixes of unequal length and numeric atoms distinct from bit leaves.
    items = [('()', ''), ('(())',''), ('((),())',''), ('*','*'), ('(*)','*'),
             ('1','1'), ('(1)','1'), ('19','K'), ('(19)','K'), ('(1,9)','19'),
             ('(*.)','*.'), ('(.,*)','.*'), ('((*) (.,()))','*.'),
             (a,'*...'),(b,'*...'),(c,'*...')]
    for p in range(0,len(items),4):
        rows = [(f'Same({x},{y})',89 if left==right else 78)
                for (x,left),(y,right) in product(items[p:p+4],items)]
        count += inspect(rows, helper, interpreter)
    for invalid in ['Main #v => ()','Main #v v => v','Main a :: #v => a',
                    'Main s :: (a :: #v,#v) => s{v => a}']:
        execute(target('core'), ('\n'+invalid+'\n').encode(), reject=True)
    print('PASS Core interpreter and RV64I agree with',count,'Form expectations, 4 invalid captures rejected')

# Use exactly the same head as SplitCommon. Core supplies concrete values
# instead of runtime loads. Cut the resulting row into two pairs.
def split_common():
    rules = """
Use
    #v #v #v => Swap v
    _ _ _ => 0
Swap (l,h,x,y) => Pack (x,y,l,h)
Pack (..*.) => 4
Pack _ => 99
"""
    for low in range(16):
        bits = ['.*'[low >> i & 1] for i in range(4)]
        x = '((' + ''.join(bits[:2]) + '),' + ','.join(bits[2:]) + ')'
        cases = [('Use(' + ','.join(args) + ')', 4 if low == 1 else 0)
                 for args in permutations(['((*.),(..))', x, '(*...)'])]
        inspect(cases, rules, target('interpret'))
    print('PASS all 16 nibbles in six orders, interpreter and compiled Core')

if __name__ == '__main__':
    main()
    split_common()

    # Separated alternatives and unrelated heads in the same name bucket.
    inspect([('Alpha(*)',1),('Alpha(.)',2),('Also(())',3)], """
Alpha * => 1
Also () => 3
Alpha _ => 2
Alpha * => 4
""",target('interpret'))

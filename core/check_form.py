"""The interpreter and the native compiler consume the same patterns and inputs."""
from itertools import permutations, product
from pathlib import Path
from subprocess import run

ROOT = Path(__file__).resolve().parents[1]
TEST = ROOT / 'core/tests'
BUILD = ROOT / 'build'
assert __debug__

def execute(image, data, reject=False):
    p = run([ROOT / 'run', image], input=data, capture_output=True, timeout=180)
    assert p.returncode == int(reject) and (not reject or not p.stdout), (
        image, data[:200], p.stdout[:60], p.stderr[-500:])
    return p.stdout

def program(name, source):
    exe = BUILD / (name + '.elf')
    exe.write_bytes(execute(ROOT / 'core/core.elf', source))
    return exe

def inspect(cases, helper, interpreter):
    src = ('Main () => (' + ','.join(expr for expr, _ in cases) + ')\n' + helper).encode()
    expected = bytes(want for _, want in cases)
    actual = execute(program('form-suite', b'\n'+src), b'')
    interpreted = bytes(map(int, execute(interpreter, src).splitlines()))
    for results in (actual, interpreted):
        assert len(results) == len(cases), (len(results), len(cases))
        assert results == expected, [(expr, got, want) for (expr, want), got in zip(cases, results) if got != want][:10]
    return len(cases)

def main():
    BUILD.mkdir(exist_ok=True)
    modules = ['core/native/public', *[f'core/0{i}.vt' for i in range(5)],
               'common/Exact.vt', 'core/tests/Interpret.vt']
    interpreter = program('interpret', b''.join((ROOT / f).read_bytes() for f in modules))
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
    stream = program('stream', b'\n' + (TEST / 'Stream.vt').read_bytes())
    for data in (b'', b'\x00', b'\xff', bytes(range(256)), bytes(range(256))*256):
        assert execute(stream, data) == data, len(data)
    print('PASS runtime Form comparison, terminal mismatch and projection up to 65536 bytes')
    for invalid in ['Main #v => ()','Main #v v => v','Main a :: #v => a',
                    'Main s :: (a :: #v,#v) => s{v => a}']:
        execute(ROOT / 'core/core.elf', ('\n'+invalid+'\n').encode(), reject=True)
    print('PASS Core interpreter and RV64I agree with',count,'Form expectations, 4 invalid captures rejected')

if __name__ == '__main__':
    main()

"""Run closed Verto source through the forward relation and optionally the native compiler."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / 'build/run'
FORWARD = ROOT / 'build/experiment/forward.elf'

PICK = """
Pick
    #v #v => OnlyZero v
    _ #v => v
OnlyZero 0 => 7
"""

PROJECTIONS = """
Main () => (Probe((*.)),Probe(((*),(.))),Echo(((*),(.)),(*.)))
Probe #(_ : tail) => IsList tail
IsList (.) => 1
IsList . => 2
Echo a :: #v b :: #v => Class a b v
Class ((*),(.)) (*.) (*.) => 3
Class _ _ _ => 4
"""


def matcher():
    # Execute the repository matcher as input, including the helpers it calls.
    files = ('Evaluator/source/Match.vt', 'Evaluator/source/Evaluate.vt',
             'Evaluator/source/Apply.vt', 'Exact/source/Compare.vt', 'Table/source/Lookup.vt')
    heads = 'K V P C Label Anon Yes No Hash Hit Absent Matched Missing Compile Public'
    driver = """
Main () => (
    Flag(Match(P(V(1),V(1)),P(K(3),K(3)),((),())))
    Flag(Match(P(V(1),V(1)),P(K(3),K(4)),((),())))
    Flag(Match(C(Hash,V(1)),P(K(3),P(K(4),())),((),())))
)
Flag
    (?Matched,_) => 1
    ?No => 0
"""
    declarations = ''.join(f'Declare () => !{head}\n' for head in heads.split())
    return driver + declarations + '\n'.join((ROOT / 'source' / f).read_text() for f in files)


def programs():
    # Only a pattern mismatch may try the next row. None means a strict failure.
    yield 'mismatch', 'Main () => (Pick(1,2))\n' + PICK, [2]
    yield 'match', 'Main () => (Pick(0,0))\n' + PICK, [7]
    yield 'chosen arm fails', 'Main () => (Pick(1,1))\n' + PICK, None
    yield 'swallowed failure', (
        'Main () => (Drop(OnlyZero(1)))\nDrop _ => 9\nOnlyZero 0 => 7\n'), None
    yield 'never enter rejected recursion', (
        'Main () => (Only(1,2))\nOnly #v #v => Loop v\nOnly _ #v => v\nLoop x => Loop x\n'), [2]
    yield 'swap and copy', 'Main () => Flip (1,2)\nFlip (a,b) => (b,a,b)\n', [2, 1, 2]
    yield 'originals and projected tail', PROJECTIONS, [1, 1, 3]
    yield 'reorder update', (
        'Main () => Swap (1,2)\nSwap s :: (a,b) => s{a => b,b => a}\n'), [2, 1]
    yield 'recursion', (
        'Main () => Reverse (1,2,3,4) ()\nReverse () acc => acc\n'
        'Reverse (x : xs) acc => Reverse xs (x : acc)\n'), [4, 3, 2, 1]
    yield 'literal identity', (
        'Main () => (Accept(Original(())))\nOriginal () => !Free\n'
        'Accept ?Free => 11\nAccept _ => 0\n'), [11]
    yield 'constant and drop', 'Main () => (Choose(7,((1))))\nChoose 7 _ => 42\n', [42]
    yield 'site projection', 'Main () => (Locate(((7,3),(),())))\nLocate @(_,p) => p\n', [3]
    yield 'adjacent calls', (
        'Main () => Both (1,2)\nBoth (a,b) => (Keep(b),Keep(a))\nKeep x => x\n'), [2, 1]
    yield 'constructor', (
        'Main () => (Open(Make(3)))\nMake x => Mark x\n'
        'Open (?Mark,x) => x\nDeclare () => !Mark\n'), [3]
    yield 'empty tree', (
        'Main () => (Test(()),Test((())))\nTest () => 1\nTest _ => 2\n'), [1, 2]
    yield 'form only', (
        'Main () => (Test(3,3),Test(3,4))\nTest #v #v => 1\nTest _ _ => 0\n'), [1, 0]
    yield 'Match.vt as source', matcher(), [1, 0, 1]


def run(image, data):
    p = subprocess.run([RUN, image], input=data, capture_output=True, timeout=120)
    return p.returncode, p.stdout


def check(full=False):
    cases = list(programs())
    assert len(cases) == 17
    with TemporaryDirectory() as tmp:
        guest = Path(tmp) / 'program.elf'
        for name, src, want in cases:
            data = src.encode()
            status = int(want is None)
            expected = bytes(want or [])
            actual = run(FORWARD, data)
            lines = b''.join(b'%d\n' % b for b in expected)
            assert actual == (status, lines), (name, actual, status, lines)
            if full:
                code, image = run(ROOT / 'tool/seed.elf', b'\n' + data)
                assert code == 0 and image.startswith(b'\x7fELF'), name
                guest.write_bytes(image)
                native = run(guest, b'')
                assert native == (status, expected), (name, native, status, expected)
    print('PASS 17 closed programs including Match.vt and two strict failures'
          + (' against native RV64I' if full else ''))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full', action='store_true', help='compare with native RV64I')
    if not __debug__:
        parser.error('assertions must be enabled')
    check(parser.parse_args().full)

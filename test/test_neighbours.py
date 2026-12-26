"""A neighbouring word acts inside its item, once, from right to left."""
from pathlib import Path
from tempfile import TemporaryDirectory

from core_helpers import check, compile_source
from support import ROOT, execute, target


def observe(source, *expected):
    check(source, b'', bytes(expected))
    result = execute(target('interpret'), source.encode())
    assert result == b''.join(b'%d\n' % n for n in expected), (source, result)


# Every comma starts a fresh chain. No two adjacent steps commute.
observe("""Main () => (Outer Middle Inner 0,Middle Inner 0,Inner 0,0)
Inner 0 => 1
Middle 1 => 2
Outer 2 => 3
""", 3, 2, 1, 0)

# Simultaneous substitution creates (F,42). Only the second item applies F.
observe("""Main () => (See Edit (41,F),See F (42))
Edit s :: (x,y) => s{x => y,y => Next x}
Next 41 => 42
F (42) => (99)
See (?F,x) => x
See (x) => x
""", 42, 99)

# A defined but unmatched inner word cannot become a constructor.
miss = """Main () => Outer Middle Inner 0
Inner 0 => 1
Middle 2 => 9
Outer (?Middle : 1) => (3)
"""
execute(target('interpret'), miss.encode(), reject=True)
with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'miss.elf'
    image.write_bytes(compile_source(miss))
    execute(image, reject=True)


def layout(source):
    return execute(target('mixed'), source.encode())


# At the outer edge a rewrite stores. Inside a chain only its value survives.
def swap(body):
    return layout(f"""F s[16] :: [a[8], b[8]] => {body}
Swap r :: (x,y) => r{{x => y,y => x}}
Keep z => z
""")


store = swap('s{a => b,b => a}')
value = swap('(b,a)')
assert store != value
assert swap('Swap Keep s') == store
assert swap('Keep Swap s') == value


# A pending bit test must suspend every remaining neighbour.
def flip(body):
    return layout(f"""F s[8] :: [x[1], y[7]] => {body}
Flip . => *
Flip * => .
""")


assert flip('Flip Flip Flip x') == flip('Flip x') != flip('Flip Flip x')
print('PASS ordered neighbours, simultaneous edits, misses, write targets and symbolic branches')

# Supply a stricter pattern directly to the real evaluator. No new source
# syntax is required. The G rule observes F but consumes G only. F must
# subsequently turn 3 into 8. H does not satisfy the extra constraint.
probe = """Main () => (ProbeWith F,ProbeWith H)
ProbeWith outer => Byte Evaluate((Rules(()),()),(K(outer),K(G) : K(1)),())
Byte (?K,x) => x
Rules (()) => (
    (P(P(K(G),P(K(F),Anon)),K(1)),K(3))
    (P(P(K(G),Anon),Anon),K(2))
    (P(P(K(F),Anon),K(3)),K(8))
    (P(P(K(H),Anon),V(1)),V(1))
)
"""
units = ['Evaluator/source/' + name + '.vt'
         for name in ('Context', 'Match', 'Evaluate', 'Apply')]
units += ['Table/source/Lookup.vt', 'Exact/source/Compare.vt']
public = 'K V P C Label Anon Yes No Hash Hit Absent Matched Missing Compile Public F H G'
program = '\n'.join([public, probe] + [(ROOT / 'source' / f).read_text() for f in units])
with TemporaryDirectory() as tmp:
    image = Path(tmp) / 'context.elf'
    image.write_bytes(execute(target('core'), program.encode()))
    assert execute(image) == bytes([8, 2])
print('PASS an ordinary pattern observes a further neighbour without consuming it')

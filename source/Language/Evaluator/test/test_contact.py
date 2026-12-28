"""Compare the ordinary continuations with a direct execution of Core.Settle."""
from pathlib import Path

from evaluator import probe_context_cases
from positions import adapter, packed, pure
from support import ROOT


core = (ROOT / 'source/Language/Core/source/Rewrite.vt').read_text()
reference = Path(__file__).with_name('Continuations.vt').read_text()

# Bomb rejects when demanded. Keep it in the lost body, the remaining rows,
# the right child, and finally the selected body, one at a time.
probe = """
Main (0) => Byte Try ((~,~),((K(1),Bomb ~),(Anon,K(65))),K(2))
Main (1) => Byte Try ((~,~),((V(1),V(1)) : Bomb ~),K(66))
Main (2) => Byte Pick 0
Main (3) => Byte Pick 1
Main (4) => Byte Try ((~,~),((Anon,Bomb ~),(Anon,K(67))),K(1))
Main (5) => Byte Try ((~,~),((Anon,~),(Anon,K(67))),Bomb ~)
Main (6) => Byte Try ((~,~),((P(V(1),V(1)),K(68)),(Anon,K(69))),P(K(1),K(1)))
Main (7) => Byte Try ((~,~),((P(V(1),V(1)),K(68)),(Anon,K(69))),P(K(1),K(2)))
Main (8) => IfSame ((~,(Bomb ~ : Bomb ~)),Bomb ~,(71))
Main (9) => IfSame (((1 : Bomb ~),(2 : Bomb ~)),Bomb ~,(72))
Main (10) => IfSame (((1 : Bomb ~),(1 : ~)),(73),(74))
Main (11) => IfSame (((1,~,2),(1,~,2)),(75),Bomb ~)
Main (12) => IfSame ((~,1),Bomb ~,(76))
Main (13) => IfSame ((1,~),Bomb ~,(77))
Main (14) => IfSame ((1,(Bomb ~ : ~)),Bomb ~,(78))
Main (15) => Byte Evaluate((~,~),(K((9)) : K(79)),~)
Main (16) => Byte Start(((P(K((9)),K(1)),K(81))),(9),K(0),~)
Main (17) => Byte Start(((P(K((9)),K(1)),K(81))),(9),K(1),~)
Main (18) => Keep MatchRest((~ : (1)),Bomb ~,Bomb ~)
Main (19) => Keep MatchRest(Ask(2),Bomb ~,Bomb ~)
Keep (~ : (1)) => (1)
Keep (?Ask,2) => (2)
Byte (?P,(?K,(9)),(?K,x)) => (x)
Pick n => Try ((~,~),((P(K(1),K(2)),K(68)),(Anon,K(67))),P(K(n),Bomb ~))
Bomb 0 => ~
Byte (?K,x) => (x)
Byte ~ => (70)
"""
expected = [
    b'A', b'B', b'C', None, None, b'F', b'D', b'E', b'G', b'H',
    None, b'K', b'L', b'M', b'N', b'O', None, b'Q', b'\1', b'\2',
]
cases = [(bytes([i]), out) for i, out in enumerate(expected)]
# Give the reference the actual positions of the input vocabulary.
for implementation in ('', reference + packed + adapter() + pure + core):
    probe_context_cases(probe + implementation, 'Ask', cases)
print('PASS Core.Settle and specialized matching, selection and calls')

# A projection is not free to discard a guard because the result is dead.
# Selecting L alone succeeds. Constructing (L : RL) first has to reject RL.
# A successful fixed point would take another step, so observe Step only.
paths = """
Main (0) => Show Connect((~),~)
Main (1) => Show Connect(((~)),~)
Main (2) => Show Connect(((~)),(~ : ~))
Main (3) => Show Connect((((~)) : (((~),~))),(~ : ~))
Main (4) => Show Connect((LL ~ : RR ~),(~ : Bomb ~))
Main (5) => Show Connect((RR ~ : LL ~),(~ : Bomb ~))
Main (6) => Fixed Step (Node ~ : Node ~)
LL ~ => ((~,~))
RR ~ => (((~),(~)))
Node ~ => ((~) : ((~)))
Fixed ((((~) : ((~))) : ((~) : ((~))))) => (89)
Show ~ => (0)
Show (~) => (1)
Bomb 0 => ~
"""
probe_context_cases(paths + core, '', [
    (b'\0', b'\1'), (b'\1', b'\0'), (b'\2', b'\1'), (b'\3', b'\0'),
    (b'\4', b'\0'), (b'\5', None), (b'\6', b'Y'),
])

print('PASS empty success, retained checks and ordered failure')

# Keeping an empty row succeeds. Advancing it needs a position to drop.
rows = """
Main (0) => Empty Residual((~) : ~)
Main (1) => Empty Residual(~ : ~)
Main (2) => Empty Residual(~,Bomb ~)
Main (3) => Take Residual((Bomb ~ : Bomb ~),65 : Bomb ~)
Main (4) => Take Residual(~,Bomb ~,65 : Bomb ~)
Main (5) => Residual(~,Bomb ~,70,71)
Empty ~ => (65)
Take (x : _) => (x)
Bomb 0 => ~
"""
probe_context_cases(rows + pure + core, '', [
    (b'\0', b'A'), (b'\1', None), (b'\2', b'A'),
    (b'\3', b'A'), (b'\4', b'A'), (b'\5', b'FG'),
])
print('PASS Core keeps or advances one row without opening discarded fields')

# In (item : old), L selects the new item, R reaches old. Preserve
# every position before the edit and share the entire suffix after it.
def route(steps):
    return '((' + ','.join('(~)' if step == 'R' else '~' for step in steps) + '))'


def template(start, stop, insert):
    result = route('R' * (stop + 1))
    if insert:
        result = f"({route('L')} : {result})"
    for i in reversed(range(start)):
        result = f"({route('R' * (i + 1) + 'L')} : {result})"
    return result


edits = """
Edit (pair,paths,old) => IfSame (pair,Read Connect(paths,(88 : old)),old)
Read (value) => value
"""
examples = []
for size in range(4):
    data = b'ABC'[:size]
    old = '(' + ','.join(map(str, data)) + ')' if data else '~'
    for start in range(size + 1):
        for stop in range(start, size + 2):
            for insert in (False, True):
                paths = template(start, stop, insert)
                updated = data[:start] + (b'X' if insert else b'') + data[stop:]
                # A missing endpoint rejects a hit. A miss never reads the path.
                for key, out in [(1, updated if stop <= size else None), (2, data)]:
                    i = len(examples)
                    edits += f'Main ({i}) => Edit ((1,{key}),{paths},{old})\n'
                    examples.append((bytes([i]), out))

for implementation in ('', packed + adapter() + pure):
    probe_context_cases(edits + implementation + core, 'Ask', examples)
print('PASS endpoint edits, untouched suffixes and missing positions', len(examples))

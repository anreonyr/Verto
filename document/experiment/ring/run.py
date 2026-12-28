"""Check the standalone RING compiler, its pending positions and its fixed observations."""
import os
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RUN = ROOT / 'build' / ('run.exe' if os.name == 'nt' else 'run')
SOURCE = (HERE / 'Verto-RING-7.vt').read_bytes()

# Replace only the program entry. A forced Fault exposes its second argument
# through the runner, so a different first failure cannot pass as rejection.
PROBES = b"""
// Only the tests reconstruct the previous whole-row interface.
Admit row :: (_ : input) => Choose (Meet row,input,row)
Fault (0,_) => ~
Endpoint ~ => ((~) : ((~,~,(~))))
ContactData ~ => (Endpoint ~ : Endpoint ~)
Top ((_ : _)) => 1
Tail ((_ : tail)) => tail
Check (x,y) => IfSame ((x,y),(89),(78))

Main (0) => Check (Admit(~ : ~),~)
Main (1) => Check (Admit((~ : ~) : (~ : 7)),((~ : ~) : (~ : 7)))
Main (2) => Check (Tail(Admit((~ : Fault(~,(65))) : (7 : 8))),(7 : 8))
Main (3) => Check (RunMatchRest((~),Anon,Fault(~,(65))),(~))
Main (4) => Check (PlanMatchRest((1 : 7),Fault(~,(65)),~),(1 : 7))
Main (5) => Check (RunTry((~,~),~,P(P(K(5),Fault(~,(65))),K(9))),P(K(5),K(9)))
Main (6) => Check (PlanTry(Fault(~,(65)),~,Fault(~,(66))),~)
Main (7) => Check (RunSelected(~,Fault(~,(65)),(~,~),((Anon,K(4))),~),K(4))
Main (8) => Check (Tail(PlanSelected((~ : Fault(~,(65))),Fault(~,(66)),~,(4),~)),(4))
Main (9) => RunSelected(((~,~)),V(1),(~,~),((Anon,K(5))),~)
Main (10) => Admit (7 : ~)
Main (11) => RunTry (Fault(~,(65)),Fault(~,(66)),Fault(~,(67)))
Main (12) => PlanMatchRest ((Fault(~,(65)) : Fault(~,(66))),Fault(~,(67)),~)
Main (13) => Meet ((~ : Fault(~,(65))) : (Fault(~,(66)) : Fault(~,(67))))
Main (14) => Check (Meet(~ : ~),(~))
Main (15) => Check (Meet(~ : 1),~)
Main (16) => Check (Meet((~ : Fault(~,(65))) : (1 : Fault(~,(66)))),~)
Main (17) => Check (Meet((Fault(~,(65)) : Fault(~,(66))) : 7),~)
Main (18) => Check (Meet((~ : (Hole : ~)) : (~,7)),((~,7)))
Main (19) => Check (Top(Meet(Hole : Fault(~,(65)))),1)
Main (20) => Check (Settle ContactData ~,(~))
Main (21) => Check (Meet(Hole : ContactData ~),(ContactData ~))
Main (22) => Check (Meet((Hole : Hole) : ContactData ~),(ContactData ~))
Main (23) => Check (PlanSelected(~,Fault(~,(65)),Fault(~,(66)),~,Fault(~,(67))),~)
Main (24) => Meet ((Hole : 7) : (Fault(~,(65)) : ~))
Main (25) => Meet ((~ : Fault(~,(65))) : (~ : Fault(~,(66))))
Main (26) => PlanSelected ((Fault(~,(65)) : Fault(~,(66))),Fault(~,(67)),~,~,~)
Main (27) => RunSelected (~,Fault(~,(65)),Fault(~,(66)),Fault(~,(67)),~)

// The same raw value can be a template or a mask. Interpret it at the boundary.
Main (28) => Check (Connect((~),7),(7))
Main (29) => Check (Meet((~) : 7),~)
Main (30) => Check (Connect((Hole),(7)),~)
Main (31) => Check (Meet((Hole) : (7)),((7)))

// The final two fields belong to Connect. A single mask can guard both arms.
Main (32) => Check (Reach((Hole),(Fault(~,(65))),(~),9),(9))
Main (33) => Check (Reach((Hole),(7),((~)),(7)),(7))
Main (34) => Check (SwapAfter((Hole : Hole),(7 : 8)),((8 : 7)))
Main (35) => Check (SwapAfter((~ : Hole),(7 : Fault(~,(65)))),~)
// The two singleton templates select right, then left.
SwapAfter (mask,x) => Reach (mask,x,((((~))) : ((~))),x)

// A miss must block the next mask, the next value and the final request.
Main (36) => Check (Meet((Fault(~,(65)) : Fault(~,(66))) : ~),~)
Main (37) => Check (Meet((~ : Fault(~,(65))) : ((Fault(~,(66))) : ~)),~)
Main (38) => Check (Reach(~,(7),(Fault(~,(65))),Fault(~,(66))),~)
Main (39) => Check (Connect(((~ : Fault(~,(65)))),~),~)
Main (40) => Check (Connect(((7 : Fault(~,(65)))),Fault(~,(66))),~)
Main (41) => Check (Connect((((~)) : ((~))),(7 : Fault(~,(65)))),((7 : 7)))
Main (42) => Check (Top(Connect((~),Fault(~,(65)))),1)
Main (43) => Connect ((Fault(~,(65)) : Fault(~,(66))),Fault(~,(67)))
Main (44) => Connect ((7 : Fault(~,(66))),Fault(~,(67)))
Main (45) => Connect (((~ : Fault(~,(65)))),Fault(~,(66)))
Main (46) => Connect (((~ : Fault(~,(65)))),(Fault(~,(66)) : Fault(~,(67))))
Main (47) => Meet ((Fault(~,(65)) : Fault(~,(66))) : Fault(~,(67)))

// The row's spine must be established before its first field is inspected.
Main (48) => RunTry (Fault(~,(65)),Fault(~,(66)) : Fault(~,(67)))
Main (49) => PlanMatchRest (Fault(~,(65)),~ : Fault(~,(67)))
Main (50) => PlanSelected (Fault(~,(65)),~ : Fault(~,(67)))
Main (51) => RunSelected (Fault(~,(65)),~ : Fault(~,(67)))

// A mask precedes its input. Exhaust the entire left subtree before the right.
Main (52) => Meet (Fault(~,(65)) : Fault(~,(66)))
Main (53) => Meet ((Hole : Fault(~,(65))) : (Fault(~,(66)) : Fault(~,(67))))
Main (54) => Meet (((Hole : ~) : Fault(~,(65))) : ((Fault(~,(66)) : Fault(~,(67))) : Fault(~,(68))))
Main (55) => Check (Meet(((Hole : ~) : Fault(~,(65))) : ((Fault(~,(66)) : 7) : Fault(~,(68)))),~)

// The suffix is still a Core path, including when the path is invalid.
Main (56) => Reach (Hole,Fault(~,(65)),(Fault(~,(66))),Fault(~,(67)))
Main (57) => Reach (~,Fault(~,(65)),(Fault(~,(66))),Fault(~,(67)))
Main (58) => Check (Reach((~ : Hole),(7 : Fault(~,(65))),(Fault(~,(66))),Fault(~,(67))),~)
Main (59) => Check (Reach((Hole : ~),(Fault(~,(65)) : ~),((7 : Fault(~,(66)))),Fault(~,(67))),~)
Main (60) => Reach ((Hole : ~),(Fault(~,(65)) : ~),((~ : Fault(~,(66)))),Fault(~,(67)))
Main (61) => Reach (~,~,((~ : Fault(~,(66)))),(Fault(~,(65)) : Fault(~,(67))))
Main (62) => Check (Top(Reach(~,~,(~),Fault(~,(67)))),1)
Main (63) => Check (Reach((~),7),(7))

// A miss at either pending position blocks the shared final request.
Main (64) => Check (Reach(~,~,Hole,Fault(~,(65)),((~)),(8 : 9)),(8))
Main (65) => Check (Reach(~,1,Fault(~,(65)),Fault(~,(66)),(Fault(~,(67))),~),~)
Main (66) => Reach (Hole,Fault(~,(65)),~,Fault(~,(66)),(Fault(~,(67))),~)
Main (67) => Check (Reach(~,~,~,7,(Fault(~,(65))),Fault(~,(66))),~)
"""


# Build equally deep left and right spines. All unobserved siblings fail if forced.
SPINES = b"""
Main (255 : bits) => Deep (bits,~,~)
Deep
    (~,mask,x) => Reached Meet (mask : x)
    (((0) more),mask,x) => Deep (more,(mask : Hole),(x : Fault(~,(65))))
    (((1) more),mask,x) => Deep (more,(Hole : mask),(Fault(~,(66)) : x))
Reached (_) => (89)
"""


def compile_with(compiler, program, output):
    result = run([RUN, compiler], input=program, capture_output=True, check=True)
    assert result.stdout.startswith(b'\x7fELF')
    output.write_bytes(result.stdout)
    return output


def check(work):
    core = ROOT / 'source/Language/Core/source/Rewrite.vt'
    assert core.read_bytes().strip() in SOURCE
    compiler = ROOT / 'tool/seed.elf'
    for generation in range(1, 4):
        image = compile_with(compiler, SOURCE, work / f'g{generation}.elf')
        if generation > 1:
            assert compiler.read_bytes() == image.read_bytes()
        compiler = image
        print('generation', generation, image.stat().st_size, flush=True)

    body, entry = SOURCE.rsplit(b'\nMain\n', 1)
    assert entry.strip()
    probe = compile_with(compiler, body + PROBES + SPINES, work / 'probe.elf')
    first = {
        11: 'B', 12: 'B', 13: 'B', 25: 'A', 26: 'A', 27: 'C',
        43: 'A', 44: 'B', 45: 'B', 46: 'A', 47: 'C',
        48: 'C', 49: 'C', 50: 'C', 51: 'C',
        52: 'A', 53: 'A', 54: 'C', 56: 'B', 57: 'A', 60: 'C', 61: 'B', 66: 'B',
    }
    rejects = {9, 10, 24} | set(first)
    count = PROBES.count(b'\nMain (')
    assert count <= 255
    for i in range(count):
        result = run([RUN, probe], input=bytes([i]), capture_output=True,
                     env={**os.environ, 'VERTO_TRACE': '1'})
        expected = (1, b'') if i in rejects else (0, b'Y')
        assert (result.returncode, result.stdout) == expected, (i, result.stderr)
        if i in first:
            marker = b'arg2=%02x' % ord(first[i])
            assert marker in result.stderr.split(), (i, result.stderr)
    for side in (0, 1):
        stacks = []
        for depth in (32, 8192):
            packet = bytes([255]) + bytes([side]) * depth
            result = run([RUN, probe], input=packet, capture_output=True, check=True)
            assert result.stdout == b'Y'
            stats = result.stderr.decode().strip()
            stacks.append(int(stats.split('stack=')[1].split()[0]))
            print(('left', 'right')[side], depth, stats)
        assert stacks[0] == stacks[1], (side, stacks)
    print('PASS three generations and', count, 'observation probes')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O to enable comparisons')
    with TemporaryDirectory() as tmp:
        check(Path(tmp))

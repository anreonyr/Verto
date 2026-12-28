"""Check shape, value and path observations, optionally against RING 09."""
import os
from argparse import ArgumentParser
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RUN = ROOT / 'build' / ('run.exe' if os.name == 'nt' else 'run')
SOURCE = (HERE / 'Verto-RING-10.vt').read_bytes()

# Both programs use the compiler's own 21 Core lines. The first one runs
# Step on endpoints encoded independently from the mask and the input.
BY_KEYS = b"""
ObserveShape (m : x) => ObserveRow (m,x,x)
ObserveRow row => Release Settle Frame row

// Only a stopped frame has an empty path as its first key.
Release
    (((~) : (_,row : _)) : _) => row
    _ => ~

// Read the key at RL, the second field at LRRLRL and the choices at LRRRL.
// The other template takes the mask endpoint at RRRRR. No field is forced
// unless the path to the second field exists.
Frame row => (((~) : (PairPaths ~,row : ExposePair row)) : (((~)) : (((~),(~),(~),(~),(~)))))
PairPaths ~ => ((((~),~)) : (((~,(~),(~),~,(~),~)) : ((~,(~),(~),(~),~))))
ExposePair (m,x : rest) => Linked (m,x,Frame rest)
Linked (m,x,next) => (Choices(x,LeftEnd next) : Ask(m,RightEnd next))
LeftEnd (a : _) => a
RightEnd (_ : b) => b

// The input always selects L in the mask. Its own templates either
// skip the input (LRRRL) or expose its two children (LRRRRRR).
Give (x,k) => (((~)) : (~ : Choices(x,k)))
Choices (x,k) => Given (x,k,((~,(~),(~),(~),~)))
Given (x,k,skip) => (skip,k : OpenAt(x,k,skip))
OpenAt
    (~,_,skip) => (skip)
    ((x : y),k,_) => (~,((~,(~),(~),(~),(~),(~),(~))) : Give(x,Give(y,k)))
    _ => ~

// The mask asks for RL, RRRL or RRRRL. The next mask is at LRR.
Ask
    (?Hole,k) => Send (((~),~),k)
    (~,k) => Send (((~),(~),(~),~),k)
    ((a : b),k) => Send (((~),(~),(~),(~),~),Ask(a,Ask(b,k)))
Send (q,k) => ((q) : (((~,(~),(~))) : k))
"""

SPECIALIZED = b"""
ObserveShape pair => Meet pair
// Only the old flat test inputs need grouping. Do not inspect either field.
ObserveRow row => SettlePairs PairFields row
PairFields
    (m,x : rest) => ((m : x) : PairFields rest)
    result => (~ : result)
"""

REST = b"""
// Only probes 3, 4, 12 and 49 still supply a completed submatch.
RunMatchRest row :: (_,_,_) => RunMore row
RunMore
    ((env),pat,item) => RunMatch (pat,item,env)
    (result : _) => result
PlanMatchRest row :: (_,_,_) => PlanMore row
PlanMore
    ((env),pat,item) => PlanMatch (pat,item,env)
    (result : _) => result
"""

PROBES = b"""
// Only the tests reconstruct the previous whole-row interface.
Admit row :: (_ : input) => Choose (ObserveShape row,input,row)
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
Main (13) => ObserveShape ((~ : Fault(~,(65))) : (Fault(~,(66)) : Fault(~,(67))))
Main (14) => Check (ObserveShape(~ : ~),(~))
Main (15) => Check (ObserveShape(~ : 1),~)
Main (16) => Check (ObserveShape((~ : Fault(~,(65))) : (1 : Fault(~,(66)))),~)
Main (17) => Check (ObserveShape((Fault(~,(65)) : Fault(~,(66))) : 7),~)
Main (18) => Check (ObserveShape((~ : (Hole : ~)) : (~,7)),((~,7)))
Main (19) => Check (Top(ObserveShape(Hole : Fault(~,(65)))),1)
Main (20) => Check (Settle ContactData ~,(~))
Main (21) => Check (ObserveShape(Hole : ContactData ~),(ContactData ~))
Main (22) => Check (ObserveShape((Hole : Hole) : ContactData ~),(ContactData ~))
Main (23) => Check (PlanSelected(~,Fault(~,(65)),Fault(~,(66)),~,Fault(~,(67))),~)
Main (24) => ObserveShape ((Hole : 7) : (Fault(~,(65)) : ~))
Main (25) => ObserveShape ((~ : Fault(~,(65))) : (~ : Fault(~,(66))))
Main (26) => PlanSelected ((Fault(~,(65)) : Fault(~,(66))),Fault(~,(67)),~,~,~)
Main (27) => RunSelected (~,Fault(~,(65)),Fault(~,(66)),Fault(~,(67)),~)

// The same raw value can be a template or a mask. Interpret it at the boundary.
Main (28) => Check (Connect((~),7),(7))
Main (29) => Check (ObserveShape((~) : 7),~)
Main (30) => Check (Connect((Hole),(7)),~)
Main (31) => Check (ObserveShape((Hole) : (7)),((7)))

// A single mask can guard both arms of a suspended Connect.
Main (32) => Check (ObserveRow((Hole),(Fault(~,(65))) : Connect((~),9)),(9))
Main (33) => Check (ObserveRow((Hole),(7) : Connect(((~)),(7))),(7))
Main (34) => Check (SwapAfter((Hole : Hole),(7 : 8)),((8 : 7)))
Main (35) => Check (SwapAfter((~ : Hole),(7 : Fault(~,(65)))),~)
// The two singleton templates select right, then left.
SwapAfter (mask,x) => ObserveRow (mask,x : Connect(((((~))) : ((~))),x))

// A miss must block the next mask, the next value and the final request.
Main (36) => Check (ObserveShape((Fault(~,(65)) : Fault(~,(66))) : ~),~)
Main (37) => Check (ObserveShape((~ : Fault(~,(65))) : ((Fault(~,(66))) : ~)),~)
Main (38) => Check (ObserveRow(~,(7) : Connect((Fault(~,(65))),Fault(~,(66)))),~)
Main (39) => Check (Connect(((~ : Fault(~,(65)))),~),~)
Main (40) => Check (Connect(((7 : Fault(~,(65)))),Fault(~,(66))),~)
Main (41) => Check (Connect((((~)) : ((~))),(7 : Fault(~,(65)))),((7 : 7)))
Main (42) => Check (Top(Connect((~),Fault(~,(65)))),1)
Main (43) => Connect ((Fault(~,(65)) : Fault(~,(66))),Fault(~,(67)))
Main (44) => Connect ((7 : Fault(~,(66))),Fault(~,(67)))
Main (45) => Connect (((~ : Fault(~,(65)))),Fault(~,(66)))
Main (46) => Connect (((~ : Fault(~,(65)))),(Fault(~,(66)) : Fault(~,(67))))
Main (47) => ObserveShape ((Fault(~,(65)) : Fault(~,(66))) : Fault(~,(67)))

// The row's spine must be established before its first field is inspected.
Main (48) => RunTry (Fault(~,(65)),Fault(~,(66)) : Fault(~,(67)))
Main (49) => PlanMatchRest (Fault(~,(65)),~ : Fault(~,(67)))
Main (50) => PlanSelected (Fault(~,(65)),~ : Fault(~,(67)))
Main (51) => RunSelected (Fault(~,(65)),~ : Fault(~,(67)))

// A mask precedes its input. Exhaust the entire left subtree before the right.
Main (52) => ObserveShape (Fault(~,(65)) : Fault(~,(66)))
Main (53) => ObserveShape ((Hole : Fault(~,(65))) : (Fault(~,(66)) : Fault(~,(67))))
Main (54) => ObserveShape (((Hole : ~) : Fault(~,(65))) : ((Fault(~,(66)) : Fault(~,(67))) : Fault(~,(68))))
Main (55) => Check (ObserveShape(((Hole : ~) : Fault(~,(65))) : ((Fault(~,(66)) : 7) : Fault(~,(68)))),~)

// Only positions that survive a match can demand the suspended Connect.
Main (56) => ObserveRow (Hole,Fault(~,(65)) : Connect((Fault(~,(66))),Fault(~,(67))))
Main (57) => ObserveRow (~,Fault(~,(65)) : Connect((Fault(~,(66))),Fault(~,(67))))
Main (58) => Check (ObserveRow((~ : Hole),(7 : Fault(~,(65))) : Connect((Fault(~,(66))),Fault(~,(67)))),~)
Main (59) => Check (ObserveRow((Hole : ~),(Fault(~,(65)) : ~) : Connect(((7 : Fault(~,(66)))),Fault(~,(67)))),~)
Main (60) => ObserveRow ((Hole : ~),(Fault(~,(65)) : ~) : Connect(((~ : Fault(~,(66)))),Fault(~,(67))))
Main (61) => ObserveRow (~,~ : Connect(((~ : Fault(~,(66)))),(Fault(~,(65)) : Fault(~,(67)))))
Main (62) => Check (Top(ObserveRow(~,~ : Connect((~),Fault(~,(67))))),1)
Main (63) => Check (ObserveRow Connect((~),7),(7))

// A miss at either pending position blocks the shared final request.
Main (64) => Check (ObserveRow(~,~,Hole,Fault(~,(65)) : Connect(((~)),(8 : 9))),(8))
Main (65) => Check (ObserveRow(~,1,Fault(~,(65)),Fault(~,(66)) : Connect((Fault(~,(67))),~)),~)
Main (66) => ObserveRow (Hole,Fault(~,(65)),~,Fault(~,(66)) : Connect((Fault(~,(67))),~))
Main (67) => Check (ObserveRow(~,~,~,7 : Connect((Fault(~,(65))),Fault(~,(66)))),~)

// Identical fields can be a template and target, or a mask and input.
Main (68) => Check (Top(ObserveRow Connect((~),Fault(~,(65)))),1)
Main (69) => ObserveRow ((~),Fault(~,(65)) : Connect((~),8))
Main (70) => Check (ObserveRow Connect(~,Fault(~,(65))),~)
Main (71) => Check (ObserveRow(~,~ : Connect((~),8)),(8))

// A discarded call must not even reveal the template's outer shape.
Main (72) => Check (ObserveRow(~,7 : Connect(Fault(~,(65)),Fault(~,(66)))),~)
Main (73) => ObserveRow (Hole,Fault(~,(65)) : Connect(Fault(~,(66)),Fault(~,(67))))
Main (74) => Check (ObserveRow(Hole,Fault(~,(65)) : Connect(7,Fault(~,(66)))),~)
Main (75) => ObserveRow (7,Fault(~,(65)) : Connect((~),8))

// A result may itself contain a mask, a pair or a suspended failure.
Main (76) => Check (ObserveRow(Hole,~ : Connect((~),Hole)),(Hole))
Main (77) => Check (ObserveRow(~,~ : Connect((~),(~))),((~)))
Main (78) => Check (ObserveRow Connect((~),(7 : 8)),((7 : 8)))
Main (79) => Check (Top(ObserveRow(Hole,~ : Connect((~),Fault(~,(65))))),1)

// Even exactly two adjacent positions interact. No third field is needed.
Main (80) => Check (ObserveRow((~),7),~)
Main (81) => ObserveRow ((~),Fault(~,(65)))
Main (82) => Check (ObserveRow(~,7 : Fault(~,(65))),~)
Main (83) => ObserveRow (Hole,Fault(~,(65)) : Fault(~,(66)))

// A live pair can also be data. Never settle a value just because it has keys.
Still ~ => ((~) : ((~)))
Cycle ~ => (Still ~ : Still ~)
Main (84) => Check (Step Cycle ~,(Cycle ~))
Main (85) => Check (ObserveShape(Hole : Cycle ~),(Cycle ~))
Main (86) => Check (ObserveRow(Hole,Fault(~,(65)) : (Cycle ~)),(Cycle ~))
Main (87) => Check (Settle(~,7),(~,7))
Main (88) => Check (ObserveRow(~,7),~)

// Before opening either field, prove the second position exists.
Main (89) => ObserveRow (Fault(~,(65)) : Fault(~,(66)))
Main (90) => ObserveRow (Hole,Fault(~,(65)),Fault(~,(66)) : Fault(~,(67)))
Main (91) => Check (ObserveRow((Hole : ~),(Fault(~,(65)) : 7) : Fault(~,(66))),~)
Main (92) => ObserveRow ((Hole : ~),(Fault(~,(65)) : ~) : Fault(~,(66)))
Main (93) => Check (Top(ObserveRow(Fault(~,(65)))),1)
Main (94) => Check (ObserveRow(Hole,~ : ContactData ~),~)
Main (95) => Check (ObserveRow(Hole,~ : (ContactData ~)),(ContactData ~))

// Capture the occurrence before examining its contents. Only repeats compare.
Paid ((links,_)) => Tests (links,~)
Main (96) => Check (RunMatch(P(V(1),V(1)),P(K(7),K(7)),(~,~)),((~,((1,K(7))))))
Main (97) => Check (RunMatch(P(V(1),V(1)),P(K(7),K(8)),(~,~)),~)
Main (98) => Check (RunMatch(P(V(1),V(1)),P(~,~),(~,~)),((~,((1,~)))))
Main (99) => Check (Top(RunMatch(V(1),Fault(~,(65)),(~,~))),1)
Main (100) => Check (Top(PlanMatch(V(1),Fault(~,(65)),(~,~))),1)
Main (101) => Check (Paid PlanMatch(V(1),(4),(~,((1,(3))))),(Jump(~,Fork(Open(3),Open(4)))))
Main (102) => Check (Paid PlanMatch(C(Hash,V(1)),(4),(~,((1,(Jump((254,1),3)))))),(Jump((254),Fork(Leaves(3),Leaves(4)))))
Main (103) => Check (RunMatch(Label(1,V(1)),K(7),(~,~)),((~,((1,K(7))))))
Main (104) => Check (PlanMatch(Label(1,Anon),(4),(~,~)),((~,((1,(4))))))

// Unknown, known empty at an address, and literal empty have different effects.
Main (105) => Check (PlanMatch(~,(~,~),(~,~)),((~,~)))
Main (106) => Check (PlanMatch(~,(Arg,~),(~,~)),(((~),~)))
Main (107) => Check (PlanMatch(~,(Arg),(~,~)),((((Open(Arg))),~)))
Main (108) => Check (PlanMatch(P(Anon,Anon),(Arg),(~,~)),((((PairTest(Arg))),~)))
Main (109) => Check (PlanMatch(P(~,K(8)),(P(1,2),~,((9))),(~,~)),(~,Open(1)))
Main (110) => Check (PlanMatch(P(~,K(8)),(P(1,2),(~),((9))),(~,~)),~)
Main (111) => Check (PlanMatch(P(~,P(~,K(8))),(P(1,P(2,3)),~,(~,((9)))),(~,~)),(~,Open(1),Open(2)))
Main (112) => Check (Paid PlanMatch(P(~,~),(Arg),(~,~)),(PairTest(Arg),Open(RefA(RefB(Arg))),Open(RefB(RefB(Arg)))))
Main (113) => Check (PlanMatch(C(Hash,V(1)),(4),(~,~)),(((~),((1,(Jump((254,1),4)))))))

// The pattern, input and environment fail with A, B and C respectively.
Main (114) => RunMatch (C(Hash,Fault(~,(65))),Fault(~,(66)),Fault(~,(67)))
Main (115) => PlanMatch (C(Hash,Fault(~,(65))),Fault(~,(66)),Fault(~,(67)))
Main (116) => RunMatch (Label(1,Fault(~,(65))),Fault(~,(66)),Fault(~,(67)))
Main (117) => PlanMatch (Label(1,Fault(~,(65))),Fault(~,(66)),Fault(~,(67)))
Main (118) => Check (RunMatch(P(~,Fault(~,(65))),P(K(7),Fault(~,(66))),Fault(~,(67))),~)
Main (119) => Check (PlanMatch(P(~,Fault(~,(65))),(P(1,2),((7)),Fault(~,(66))),(~,~)),~)
Main (120) => PlanMatch (P(~,Fault(~,(65))),(P(1,2),~,Fault(~,(66))),(~,~))
Main (121) => Check (Top(RunMatch(Anon,Fault(~,(66)),Fault(~,(67)))),1)
Main (122) => Check (Top(PlanMatch(Anon,Fault(~,(66)),Fault(~,(67)))),1)
Main (123) => RunMatch (C(7,Anon),7,(~,~))
Main (124) => PlanMatch (C(7,Anon),(7),(~,~))
Main (125) => PlanMatch (~,(Fault(~,(66))),Fault(~,(67)))
Main (126) => RunMatch (V(1),Fault(~,(66)),(~,((1,Fault(~,(65))))))
Main (127) => Check (Top(PlanMatch(V(1),Fault(~,(66)),(~,((1,Fault(~,(65))))))),1)
Main (128) => Check (PlanMatch(K(Fault(~,(65))),(7,~,~),(~,~)),~)
Main (129) => Check (RunMatch(C(Hash,Anon),Fault(~,(66)),(~,~)),((~,~)))
Main (130) => Check (PlanMatch(C(Hash,Anon),(Fault(~,(66))),(~,~)),((~,~)))
Main (131) => Check (PlanMatch(P(V(1),V(2)),(P(3,4),~,~),(~,~)),((~,((2,(4)),(1,(3))))))
"""


# Build equally deep left and right spines. All unobserved siblings fail if forced.
SPINES = b"""
Main (255 : bits) => Deep (bits,~,~)
Deep
    (~,mask,x) => Matched ObserveShape (mask : x)
    (((0) more),mask,x) => Deep (more,(mask : Hole),(x : Fault(~,(65))))
    (((1) more),mask,x) => Deep (more,(Hole : mask),(Fault(~,(66)) : x))
Matched (_) => (89)

// Keep one fact and one pattern along the chosen spine.
// Every sibling is ignored. A demanded sibling fails immediately.
Main (254,kind : bits) => Branch (bits,kind,~,~,~,(~))
Branch
    (~,0,m,x,_,_) => Matched RunMatch (m,x,(~,~))
    (~,1,m,_,p,f) => Matched PlanMatch (m,(p : f),(~,~))
    (((0) more),kind,m,x,p,f)
        => Branch (more,kind,P(m,Anon),P(x,Fault(~,(65))),P(p,Fault(~,(65))),(f,Fault(~,(65))))
    (((1) more),kind,m,x,p,f)
        => Branch (more,kind,P(Anon,m),P(Fault(~,(66)),x),P(Fault(~,(66)),p),(Fault(~,(66)),f))
"""


def compile_with(compiler, program, output):
    result = run([RUN, compiler], input=program, capture_output=True, check=True)
    assert result.stdout.startswith(b'\x7fELF')
    output.write_bytes(result.stdout)
    return output


def check(work, before):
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
    variants = [('core', body + BY_KEYS + REST), ('specialized', body + SPECIALIZED + REST)]
    if before:
        old, _ = before.read_bytes().rsplit(b'\nMain\n', 1)
        assert core.read_bytes().strip() in old and b'RunMatchRest row' in old
        variants.insert(0, ('before', old + SPECIALIZED))
    for name, rules in variants:
        probe = compile_with(compiler, rules + PROBES + SPINES, work / f'{name}.elf')
        verify(name, probe)


def verify(name, probe):
    first = {
        11: 'B', 12: 'B', 13: 'B', 25: 'A', 26: 'A', 27: 'C',
        43: 'A', 44: 'B', 45: 'B', 46: 'A', 47: 'C',
        48: 'C', 49: 'C', 50: 'C', 51: 'C',
        52: 'A', 53: 'A', 54: 'C', 56: 'B', 57: 'A', 60: 'C', 61: 'B', 66: 'B',
        69: 'A', 73: 'B', 81: 'A', 83: 'B', 89: 'B', 90: 'C', 92: 'B',
        114: 'A', 115: 'B', 116: 'C', 117: 'C', 120: 'A', 125: 'B', 126: 'A',
    }
    rejects = {9, 10, 24, 75, 123, 124} | set(first)
    count = PROBES.count(b'\nMain (')
    assert count <= 254
    for i in range(count):
        result = run([RUN, probe], input=bytes([i]), capture_output=True,
                     env={**os.environ, 'VERTO_TRACE': '1'}, timeout=15)
        expected = (1, b'') if i in rejects else (0, b'Y')
        assert (result.returncode, result.stdout) == expected, (name, i, result.stderr)
        if i == 75:
            assert b'arg2=41' not in result.stderr.split(), (name, i, result.stderr)
        if i in first:
            marker = b'arg2=%02x' % ord(first[i])
            assert marker in result.stderr.split(), (name, i, result.stderr)
    for operation, prefix in [('shape', [255]), ('run', [254, 0]), ('plan', [254, 1])]:
        for side in (0, 1):
            stacks = []
            for depth in (32, 8192):
                packet = bytes(prefix) + bytes([side]) * depth
                result = run([RUN, probe], input=packet, capture_output=True, check=True, timeout=15)
                assert result.stdout == b'Y'
                stats = result.stderr.decode().strip()
                stacks.append(int(stats.split('stack=')[1].split()[0]))
                print(name, operation, ('left', 'right')[side], depth, stats)
            if name != 'before':
                assert stacks[0] == stacks[1], (name, operation, side, stacks)
    print('PASS', name, count, 'observation probes', flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O to enable comparisons')
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--before', type=Path, help='path to the original Verto-RING-9.vt')
    with TemporaryDirectory() as tmp:
        check(Path(tmp), parser.parse_args().before)

#!/usr/bin/env python3
"""Optional stress check for composition, wraparound, and simultaneous writes."""
from argparse import ArgumentParser
from pathlib import Path
from state_cases import Tests, MASK, ROOT, source


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('guest', type=Path)
    parser.add_argument('compiler', type=Path)
    parser.add_argument('--seed', type=int, default=5543721129)
    args = parser.parse_args()
    t = Tests(args)
    rng = t.rng
    print('seed',args.seed)
    t.build('chain', (ROOT/'examples/IncrementSwap.vt').read_bytes())
    for i in range(256):
        r,mem = t.state()
        if i < 2:
            r[5] = (0,MASK)[i]
        t.verify(r,mem,changed={5:r[6], 6:r[5]+1},probes=[5,6],accesses=[])
    print('PASS Increment -> Swap, 256 states including wraparound')

    names = ['alpha','bravo','carrot','dog','echo']
    pool = [1,3,4,5,6,9,11,12,13,14,15,16,*range(18,28)]
    for i in range(150):
        dest = rng.sample(pool,5)
        modes = [rng.randrange(4) for _ in dest]
        left = [rng.randrange(5) for _ in dest]
        right = [rng.randrange(5) for _ in dest]
        constants = [rng.choice([rng.getrandbits(64),0,1,2047,2048,-1,-2049]) for _ in dest]
        updates = list(zip(modes,left,right,constants))
        edits = []
        for name,(op,a,b,c) in zip(names,updates):
            text = [f"#{names[a]}", f"['+',#{names[a]},#{names[b]}]",
                    f"['+',#{names[a]},{c}]", str(c)][op]
            edits.append(f"#{name} => {text}")
        rng.shuffle(edits)
        sites = ', '.join(f"['R', {q}]" for q in dest)
        src = source(f"""Platform ~ => [[{sites}]]
Main point => point -> Transform
@Shape [{', '.join(names)}]
    Transform => $ {{ {', '.join(edits)} }}""")
        try:
            t.build(f'mixed-{i}',src)
            for _ in range(12):
                r,mem = t.state()
                old = [r[n] for n in dest]
                result = {}
                for d,(op,a,b,c) in zip(dest,updates):
                    result[d] = (old[a],old[a]+old[b],old[a]+c,c)[op]
                t.verify(r,mem,changed=result,probes=dest[:2],accesses=[])
        except Exception:
            print(src.decode())
            raise
    print('PASS 150 mixed five-register updates, 1800 states')
    print('PASS',len(t.items),'sources,',t.count,'executions')


if __name__=='__main__':
    main()

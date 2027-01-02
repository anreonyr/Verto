"""Exercise independently generated Site and Form trees."""
from pathlib import Path
import random


def encode(t):
    if t is None:
        return b'N'
    if type(t) is int:
        return b'A'+bytes([t])
    return b'P'+encode(t[0])+encode(t[1])


def leaves(t):
    if t is None:
        return b''
    if type(t) is int:
        return bytes([t])
    return leaves(t[0])+leaves(t[1])


def sample(rng,depth):
    if not depth or rng.randrange(10)<4:
        return rng.choice([None,0,255,65,80,78,rng.randrange(256)])
    return sample(rng,depth-1),sample(rng,depth-1)


def trials(rng,n):
    for s,t in [(None,(None,None)),(1,(None,1)),(((0,1),255),(0,(1,255))),
                ((None,65),(65,None)),(None,None),((0,255),(0,255))]:
        yield s,t,t,s
        yield s,s,t,t
    for left in [False,True]:
        t=None
        for j in range(256):
            t=(t,j) if left else (j,t)
        yield t,t,None,t
    def next_tree(t):
        k=rng.randrange(5)
        if k==0: return t
        if k==1: return t,None
        if k==2: return None,t
        return sample(rng,7)
    for _ in range(n):
        s=sample(rng,7)
        f=sample(rng,6)
        yield s,next_tree(s),f,next_tree(f)


def name_input(count):
    # Force real values on both sides of a non-octet identity page.
    names=', '.join(f'Name{j}' for j in range(count))
    return f"""{names.replace(",","")} LastName
Main [q] => Distinct [[{names}, Last q], ~]
Last (........) => Name0
Last (*.......) => Name256
Last _ => LastName
Distinct [~, _] => ['Y']
Distinct [[x : more], seen] => Has [x, seen]
    'Y' => ['N']
    'N' => Distinct [more, [x : seen]]
Has [x, [x : _]] => 'Y'
Has [x, [_ : rest]] => Has [x, rest]
Has [_, ~] => 'N'
""".encode()


def verify(image, compile_program, run):
    image.write_bytes(compile_program(Path(__file__).with_name('CheckTrees.vt').read_bytes()))
    for count, (s, t, f, g) in enumerate(trials(random.Random(73), 1024), 1):
        data = b''.join(map(encode, (s, t, f, g)))
        flags = [s == t, f == g, (s, f) == (t, g), leaves(s) == leaves(t), leaves(f) == leaves(g), True]
        expected = bytes(89 if flag else 78 for flag in flags) + b''.join(map(encode, (s, f, s, g, t, f)))
        status, output, _ = run(image, data)
        if status or output != expected:
            raise ValueError('tree', count, data[:80], output[:80], expected[:80])
    image.write_bytes(compile_program(name_input(530)))
    for n, expected in enumerate((b'N', b'N', b'Y')):
        if run(image, bytes([n])) != (0, expected, -1):
            raise ValueError('name page', n)
    print('PASS', count, 'four-tree inputs and 530 non-byte identities')

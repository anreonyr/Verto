"""Compare the compiler's actual rewrite rules with an independent pair model."""
import itertools
from pathlib import Path
import subprocess


# A separate mathematical model. None is Nil. A single result may itself be Nil.
def row(*items):
    tail=None
    for item in reversed(items):
        tail=(item,tail)
    return tail


def pair(x):
    return isinstance(x,tuple)


def single(x):
    return pair(x) and x[1] is None


def two(x):
    return pair(x) and single(x[1])


def join(a,b):
    if single(a) and single(b):
        return row((a[0],b[0]))


def connect(path,tree):
    if single(path):
        p=path[0]
        while p is not None:
            if not pair(p) or not pair(tree) or p[0] not in (None,row(None)):
                return None
            tree=tree[int(p[0] is not None)]
            p=p[1]
        return row(tree)
    if pair(path):
        return join(connect(path[0],tree),connect(path[1],tree))


def apply(x,y,w):
    if single(x) and single(y) and pair(w):
        return join(connect(x[0],w),connect(y[0],w[::-1]))


def step(w):
    if pair(w) and all(pair(side) and single(side[0]) for side in w):
        (p,x),(q,y)=w
        return apply(connect(q,x),connect(p,y),w)


def settle(w):
    for _ in range(64):
        result=step(w)
        if result is None:
            return w
        w=result[0]
    raise ValueError('test case failed to stop')


def reference(op,w):
    if op=='T': return settle(w)
    if op=='S': return step(w)
    if op=='A' and pair(w) and two(w[1]): return apply(w[0],w[1][0],w[1][1][0])
    if op=='J' and two(w): return join(w[0],w[1][0])
    if op=='C' and two(w): return connect(w[0],w[1][0])
    if op=='N':
        if two(w):
            if w[0] is None: return w[1][0]
            if single(w[0]): return settle(w[0][0])
        raise LookupError('malformed Next')
    return None


def wire(x):
    if x is None: return b'0'
    if pair(x): return b'1'+wire(x[0])+wire(x[1])
    return bytes([x])


def endpoint(payload):
    return (row(row(None)),(row(row(None,row(None),row(None))),payload))


def cases():
    a,b,c=65,66,67
    leaves=[None,a,b,row(None),row(a),(a,b),((a,b),c),(a,(b,c))]
    left=row(row(None))
    right=row(row(row(None)))
    paths=[None,a,row(None),row(a),left,right,row(row(None,row(None))),
           row(row(row(None),None)),(left,right),(right,left),((left,left),right),(row(None),a)]
    for key,w in itertools.product(paths,leaves):
        yield 'C',row(key,w)
    for u,v in itertools.product(leaves,leaves):
        yield 'J',row(u,v)
    for p,q in itertools.product([row(None),left,right,(left,right),a],repeat=2):
        for w in [(a,b),((a,b),c),None]:
            yield 'A',row(row(p),row(q),w)
    for w in leaves+[row(a,b,c),row(None,row(a),a),row(None,row(a)),row(row(b),a)]:
        for op in 'SACJTN':
            yield op,w
    for m in range(1,7):
        w=(a,b)
        for _ in range(m): w=tuple(map(endpoint,w))
        yield 'S',w
        yield 'T',w
        yield 'N',row(row(w),c)
        yield 'N',row(None,w)
    for p,q in itertools.product([None,row(None),row(row(None)),a],repeat=2):
        w=((row(p),(left,right)),(row(q),(right,left)))
        yield 'S',w
        yield 'T',w


def verify(image, compile_program, run):
    rules = Path('Compiler/Core/Rewrite.vt').read_bytes()
    checks = Path(__file__).with_name('Endpoints.vt').read_bytes()
    image.write_bytes(compile_program(b'LeafA LeafB LeafC\n' + rules + b'\n' + checks))
    image.chmod(0o755)
    finite = unbounded = 0
    for op, value in cases():
        data = op.encode() + wire(value)
        try:
            expected = (0, wire(reference(op, value)))
        except ValueError:
            # A finite prefix with no result must not emit output. Kill
            # only this child if the native wall-clock deadline expires.
            assert op == 'T'
            bounded = value
            for _ in range(64):
                bounded = step(bounded)[0]
            assert run(image, b'B' + wire(value))[:2] == (0, wire(bounded))
            try:
                trial = subprocess.run([image], input=data, capture_output=True, timeout=0.1)
            except subprocess.TimeoutExpired as timeout:
                assert not timeout.stdout
            else:
                raise ValueError("unexpected termination", trial)
            unbounded += 1
            continue
        except LookupError:
            expected = (1, b'')
        actual = run(image, data)[:2]
        if actual != expected:
            raise ValueError('Core', data, expected, actual)
        finite += 1
    if run(image, b'L')[:2] != (0, b'1A0') or run(image, b'F')[:2] != (1, b''):
        raise ValueError('path selected the wrong observation')
    print('PASS Core', finite + 2, 'cases,', unbounded, 'bounded prefixes')

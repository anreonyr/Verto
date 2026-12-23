"""Read the actual Rewrite.vt and execute its self-application using local rules."""
from pathlib import Path

import lower
import naive
from reader import BUILD, execute
from reduce_tree import normal
from sites import Cell, update

HERE = Path(__file__).resolve().parent
REF = HERE.parent / 'reflection'
O = b'\0'


def pair(a, b):
    return b'\1' + a + b


def seq(*xs):
    result = O
    for x in reversed(xs):
        result = pair(x, result)
    return result


def shared_omega():
    """Ask for A only. Its contraction neither advances nor destroys B."""
    empty = Cell()
    k = Cell(empty, empty)
    ident = Cell(Cell(empty, Cell(empty, k)), k)
    dup = Cell(Cell(empty, Cell(empty, ident)), ident)
    b = Cell(dup, dup)
    a = Cell(Cell(k, empty), b)
    assert a.children[1] is b and update(b) is not None
    a.children = update(a)
    assert a.children == () and update(a) is None
    assert b.children == (dup, dup) and update(b) is not None
    print('A = K O Ω 与 B = Ω 共用同一处 Ω。只求 A，一步得到 O，B 仍可归约。')


def report():
    before = execute('image')
    after = execute('reflect', before)
    source = (REF / 'Rewrite.vt').read_bytes()
    rewrite = lower.compile_source(source, 'Rewrite')
    reflect = lower.compile_source((HERE / 'Self.vt').read_bytes() + b'\n' + source, 'Reflect')
    local = lower.compile_source((HERE / 'Local.vt').read_bytes(), 'Normal')
    query = lower.apply(reflect, seq(before))
    answer, counts = normal(query)
    assert answer == lower.data(seq(after)) and lower.value(answer) == after
    print('自改写程序、闭合应用的编码长度', len(reflect), len(query))
    print('三条规则的共享归约次数', counts[0], '合计', sum(counts[0]))
    print('改写结果与 RV64I 逐字节一致，变化下标',
          [i for i, (a, b) in enumerate(zip(before, after)) if a != b])

    a, b = O, seq(O)
    args = seq(pair(a, b), seq(O))
    for table, label, want in [(before, '旧', a), (after, '新', b)]:
        out, _ = normal(lower.apply(rewrite, seq(table, args)))
        assert lower.value(out) == seq(want)
        print(label + '规则读取 (A : B) 的 L，得到', 'A' if want == a else 'B')
    shared_omega()
    naive.check()
    return dict(before=before, after=after, rewrite=rewrite, reflect=reflect,
                local=local, query=query, answer=answer, nested=lower.apply(local, seq(query)))


if __name__ == '__main__':
    output = BUILD / 'experiment' / 'trees'
    output.mkdir(exist_ok=True)
    for name, tree in report().items():
        (output / (name + '.tree')).write_bytes(tree)
    print('生成的前序串保存在', output)

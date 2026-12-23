"""Route one write through a stored path, then rewrite the reader itself."""
from trees import decode, direct, encode, execute, items, observe, path, reflect, seq


def main():
    a, b = None, seq(None)
    old = seq(a, a)
    slot = path('R')
    world = (old, slot)
    assert direct('Read', world, slot) == slot
    first = direct('Write', world, slot, path('LRL'))
    second = direct('Write', first, slot, b)
    assert first == (old, path('LRL')) and second == (seq(a, b), path('LRL'))
    print('右侧的路径指向自己。第一次写入把它改成 LRL。')
    print('第二次写入沿 LRL 把 (A A) 改为 (A B)。')

    before = execute('image')
    after = execute('reflect', before)
    w, v = decode(before), decode(after)
    changed = [i for i, (x, y) in enumerate(zip(items(w), items(v)), 1) if x != y]
    offsets = [i for i, (x, y) in enumerate(zip(before, after)) if x != y]
    print('规则表作用于自身，前后编码长度', len(before), len(after))
    print('改变的行', changed, '变化的字节下标（从零起算）', offsets)
    for rules, label in ((w, '原规则'), (v, '新规则')):
        value = observe(rules, (a, b), 'L')
        print(label, '观察 (A : B) 的 L，读到', {a: 'A', b: 'B'}[value])
    print('新规则再次作用于自身，结果相同' if encode(reflect(v)) == after
          else '新规则仍有变化')


if __name__ == '__main__':
    main()

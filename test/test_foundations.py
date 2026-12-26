"""The same bytes expose three different questions: cut, observation, write."""
import sys

from support import ROOT, execute, target

sys.path.append(str(ROOT / 'source/Language/Layout/test'))
from check_cpu import code, run_case


def layout(src):
    report = execute(target('map'), (src + '\n').encode()).decode()
    return [(k, int(p), int(w), int(a)) for k, p, w, a in
            (line.split() for line in report.splitlines())]


def exchange(size, fields='a, b'):
    return f'Swap s[{8*size}] :: [n[8], {fields}] => s{{a => b, b => a}}'


for size in range(2, 9):
    width = 4 * (size - 1)
    src = exchange(size)
    explicit = exchange(size, f'a[{width}], b[{width}]')
    assert layout(src) == layout(explicit)
    assert [row[:3] for row in layout(src)] == [
        ('s', 0, 8 * size), ('n', 0, 8), ('a', 8, width), ('b', 8+width, width)]
    assert code(src) == code(explicit)

    def swap(x):
        mask = (1 << width) - 1
        a, b = (x >> 8) & mask, x >> (8 + width)
        return (x & 255) | (b << 8) | (a << (8 + width))

    # n occupies a byte. Its contents do not constrain the cut.
    inputs = [int.from_bytes(bytes([n] + [17*i for i in range(1, size)]), 'little')
              for n in (size, size-1)]
    run_case(src, inputs + list(map(swap, inputs)), edit=swap)

for bad in (exchange(3).replace('s{a => b, b => a}', '(b, a)'),
            exchange(3).replace('[24]', '[23]'), exchange(3, 'a[7], b[9]'),
            exchange(4, 'a, b[_ 8]')):
    execute(target('map'), bad.encode(), reject=True)
    code(bad, deny=True)

assert layout(exchange(4, 'a, b[_ 4]'))[-1] == ('b', 20, 12, 4)
for alignment in (1, 4, 8):
    src = f'''Read s[24] :: [n[8], a[8], b[8 {alignment}]] => Alignment b
Alignment $(_, k, _) => i32 k'''
    assert layout(src)[-1] == ('b', 16, 8, 8)
    run_case(src, [0x221103], result=lambda _: alignment)

run_case('''Check s[24] :: [n[8], a[8], b[8]] => Total (n,s)
Total
    ((**......), $(24, _, _)) => *
    (_,_) => .''', [0x221103, 0x221102], result=lambda x: int((x & 255) == 3))

prefix = 'Read s[24] :: [n[8], data[16] :: [lo[3], 5, hi[8]]] => '
inputs = [3, 0x0803]
run_case(prefix+'Form data\nForm #v => v', inputs, result=lambda _: 0)
run_case(prefix+'Again data\nAgain [left[8], right[8]] => left',
         inputs, result=lambda x: (x >> 8) & 255)
run_case(prefix+'s{lo => (***)}', inputs, edit=lambda x: x | 0x700)
for value, contiguous in [('data', 1), ('(lo, hi)', 0)]:
    run_case(prefix+'Site '+value+'\nSite\n    @_ => *\n    _ => .',
             inputs, result=lambda _: contiguous)
print('PASS cuts, checked length, alignment, original binding and simultaneous exchange')

# All 256 headers keep their value, even when the contents disagree
# with the physical extent. The checked and unchecked paths must differ.
direct = exchange(3)
backward = direct.replace('a => b, b => a', 'b => a, a => b')
pure = exchange(3, 'a[8], b[8]').replace('s{a => b, b => a}', '(b, a)')
assert layout(backward) == layout(direct) == layout(pure)
assert code(backward) == code(direct)
samples = [n | a << 8 | b << 16 for n in range(256)
           for a, b in [(0, 255), (17, 34), (255, 0), (170, 170)]]
run_case(backward, samples, edit=lambda x: (x & 255) | (x >> 16 << 8) | (x & 0xff00) << 8)
run_case(pure, samples, result=lambda x: (x >> 16) | (x & 0xff00), writes=lambda _: [])
run_case('''Check s[24] :: [n[8], a[8], b[8]] => Total (n,s)
Total
    ((**......), $(24, _, _)) => *
    (_,_) => .''', samples, result=lambda x: int((x & 255) == 3), writes=lambda _: [])
print('PASS 1024 records, opposite update order, read-only construction and length check')

"""Infer width only from a proven binding, preserve the selected source and storage."""
from pathlib import Path
import re

from check_cpu import code, run_case
from support import execute, target


def report(source):
    return execute(target('map'), source.encode())


def reject(source):
    execute(target('map'), source.encode(), reject=True)
    code(source, deny=True)


def swap(x):
    return (x & 255) | (x >> 16 & 255) << 8 | (x >> 8 & 255) << 16


values = [0x221103, 0x221102, 0x00ff03, 0xff0003, 0x808001]
start = 'Swap s[24] :: [n[8], a, b] => '
explicit = start.replace('a, b', 'a[8], b[8]')
direct = explicit + 's{a => b, b => a}'
base = report(direct)
assert base == b's 0 24 8\nn 0 8 8\na 8 8 8\nb 16 8 8\n'
expected = code(direct)

# Exercise the guide verbatim. Pass(b) would pass a singleton instead
# of the original field and lose the evidence needed for this cut.
guide = (Path(__file__).resolve().parents[1] / 'document/widths.md').read_text(encoding='utf-8')
plain, forwarded = re.findall(r'^~~~verto\n(.*?)^~~~$', guide, re.M | re.S)
for example in (plain, forwarded):
    assert report(example) == base
    assert run_case(example, values, edit=swap) == expected
reject(forwarded.replace('Pass b', 'Pass(b)').replace('Pass a', 'Pass(a)'))

forward = 's{a => Id b, b => Id a}'
for expr, rules in [
        (forward, 'Id x => x'),
        ('s{b => Id Id a, a => Id b}', 'Id x => x'),
        (forward, 'Id x => Twice x\nTwice y => Keep Keep y\nKeep a => a'),
        (forward, 'Id x => x\nId _ => *'),
        ('s{a => Pass b, b => Pass a}', 'Pass x => x')]:
    program = start + expr + '\n' + rules
    assert report(program) == base
    assert run_case(program, values, edit=swap) == expected
    reject(program.replace('s[24]', 's[23]'))
    reject(program.replace('a, b]', 'a[7], b[9]]'))

# A mere call name, a result projection, or a later fallback proves nothing.
for rule in ['Id x => (****)', 'Id x => (x,x)', 'Id #x => x',
             'Id (x) => (***)\nId y => y', 'Id x => Id x',
             'Id x => Next x\nNext x => Id x']:
    reject(start + forward + '\n' + rule)

# The first candidate binds x, then fails. The next candidate binds x anew.
run_case('Read s[8] :: [a[3], b[5]] => Pick (a,*,b)\n'
         'Pick (x,.,_) => x\nPick (_,*,x) => x', range(256),
         result=lambda x: x >> 3, writes=lambda _: [])
reject(start + '(Id b, Id a)\nId x => x')
run_case(explicit + '(Id b, Id a)\nId x => x', values,
         result=lambda x: swap(x) >> 8, writes=lambda _: [])

# A group span can exceed its payload. Propagate only the selected bits.
for field in ('c[3],5', 'c[3],[5]', 'part[8] :: [c[3],5]'):
    for value in ('b', 'Id b'):
        source = ('Copy s[16] :: [a, b[8] :: [' + field + '], d] => '
                  's{a => ' + value + '}\nId x => x')
        fixed = source.replace('[a, b[8]', '[a[3], b[8]').replace(', d]', ', d[5]]')
        assert report(source) == report(fixed)
        run_case(source, range(0, 65536, 37), edit=lambda x: (x & ~7) | (x >> 3 & 7))
        reject('Copy s[16] :: [a[8], b[8] :: [' + field + ']] => '
               's{a => ' + value + '}\nId x => x')
print('PASS forwarded width evidence, recursive and guarded refusals, branch isolation and group payload')

# The destination has a payload too. A completely padded field can be
# copied to itself, but a one-bit source cannot be stored into zero bits.
empty = 'F s[8] :: [8] => s{s => '
run_case(empty + 's}', range(256), edit=lambda n: n, writes=lambda _: [])
reject(empty + '*}')

# No scalar variable needs a width here. The report and code generator
# must still check the whole group's four visible bits, excluding padding.
row = 'F s[8] :: [a[2],b[2],4] => s{s => '
for value in ('~', '(***)', '(b,a,a)'):
    reject(row + value + '}')
assert report(row + '(b,a)}') == b's 0 8 8\na 0 2 8\nb 2 2 2\n- 4 4 0\n'
run_case(row + '(b,a)}', range(256),
         edit=lambda n: (n & 240) | ((n & 3) << 2) | ((n & 12) >> 2))

group = 'F s[16] :: [a[8] :: [x[3],5], '
reject(group + 'b[8] :: [y[4],4]] => s{a => b}')
for expr in ('b','Id b'):
    update = '] => s{a => ' + expr + '}\nId x => x'
    both = group + 'b[8] :: [4,y[3],1]' + update
    run_case(both, range(0,65536,37), edit=lambda n: (n & ~7) | (n >> 12 & 7))
    infer = group + 'b,d' + update
    assert report(infer) == report(group + 'b[3],d[5]' + update)
    run_case(infer, range(0,65536,37), edit=lambda n: (n & ~7) | (n >> 8 & 7))
print('PASS payload on both sides, reverse propagation and zero visible bits')

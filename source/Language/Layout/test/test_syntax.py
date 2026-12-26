"""Native layout reader. Compare encoding, execution and source grouping."""
from check_cpu import Path, code, execute, stats

base = Path('examples/LiteralForms.vt').read_text().split('Set s')[0]

def store(value, shape='Byte'):
    return base + f'F s :: (x :: {shape}) => s{{x => {value}}}\n'

shapes = ['()', '.', '*', '(.)', '(*)', '(())', '((.))']
rules = 'Classify\n' + ''.join(f'    {term} => {k}\n' for k,term in enumerate(shapes,11))
for k,term in enumerate(shapes,11):
    execute(code(store('Classify '+term)+rules), [(0,8,k)])
assert code(store('Classify ((.) ())')+rules) == code(store('Classify (.)')+rules)
assert code(store('Classify ""')+rules) == code(store('Classify ()')+rules)
assert code(store('(*..**.*.)')+'// [] * .\n') == code(store('(*..**.*.)'))
code(store('*..**.*.'), True)
assert code(store('Join ((*..*), (*.*.))')+'Join\n    ((), y) => y\n    ((h : t), y) => (h : Join(t, y))\n') == code(store('(*..**.*.)'))
for text in ('[10]', '*..*', '//.*'):
    execute(code(store('"'+text+'"','Word')), [(0,32,int.from_bytes(text.encode(),'little'))])
for invalid in ('[10]', '[0]', '[1]', '[*]', '[]', '(........]', '[........)', '()', '(*..)', '(*........)'):
    code(store(invalid), True)
for invalid in ('+', '-', '()', '[0]', '[1]'):
    code(store(invalid,'Bit'), True)
# The same brackets are illegal as data, but [1] is now a valid layout
# containing one bit of padding. Check even helpers that are never called.
sample = store('(*..**.*.)')
assert code(sample+'Unused [1] => *\n') == code(sample)
for invalid in ('[0]', 'x[]', 'x[1 2 3]', '(x y)', '(x : y : z)', 'x = #v',
                'x@8', 'x@(3 9)', '(x,)', '(x,,y)', '[x,,y]'):
    code(sample+'Unused '+invalid+' => *\n', True)
print('PASS shape distinctions, quotes, comments, widths, layout syntax and malformed patterns')
for value in range(256):
    bits = ''.join('*' if value >> k & 1 else '.' for k in range(8))
    compact = code(store('('+bits+')'))
    assert compact == code(store('('+' '.join(bits)+')')), bits
    execute(compact, [(0,8,value)], tag=bits)
print('PASS all 256 byte encodings in compact and spaced notation', dict(stats))

# A run contributes one item per Bit, even on the left. Parentheses
# preserve a nested argument. Also compare a literal with a physical Byte.
for pattern in ('(*..**.*.)', '(* . . * * . * .)'):
    src = base + 'Test s :: (x :: Byte, hit :: Bit) => s{hit => Select x}\n'
    blob = code(src + 'Select\n    '+pattern+' => *\n    _ => .\n')
    if pattern == '(*..**.*.)':
        expected = blob
    assert blob == expected
    execute(blob, [(8,1,lambda x: int((x & 255)==0x59))])
    assert code(store('Select '+pattern)+'Select\n    (*..**.*.) => 89\n    _ => 99\n') == code(store('89'))
assert code(store('Select (.*)')+'Select (., *) => 89\n') == code(store('89'))
code(store('Select ((.*))')+'Select (.*) => 89\n', True)
code(store('Select (.*)')+'Select ((.*)) => 89\n', True)
code(store('Select .*')+'Select (.*) => 89\n', True)
code(store('Select (.*)')+'Select . * => 89\n', True)
print('PASS compact patterns, arity and physical fields',dict(stats))

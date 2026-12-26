"""The same spatial predicates operate on explicit Core and placed Layout data."""
import sys
from compare_core import inspect
from support import target, execute, ROOT

sys.path.insert(0, str(ROOT/'source/Language/Layout/test'))
from check_cpu import run_case

predicates = (ROOT/'source/Language/Layout/source/Library/ProjectFields.vt').read_text().split('SameSite\n',1)[1]
predicates = 'SameSite\n' + predicates
rules = predicates + """
Byte * => 1
Byte . => 0
At @p => Offset p
At _ => 99
Offset (_,p) => p
Size $c => Layout(c)
Size _ => 99
Layout (n,_,_) => n
Width $(n,_,_) => n
Width _ => 99
Keep a :: @p => Original a p
Original (_,_,#v) (_,offset) => Pick v offset
Pick (*........) n => n
Body (_,_,#v) => v
Here @(_,n) => n
Here _ => 99
Edit r :: (old :: @(_,n),x) => Check r{x => n}
Check (((_,p),(w,_,_),_),v) => Same p v w
Same #x #x w => w
Same _ _ _ => 99
Retain a :: $(w,_,_) => CheckWidth a w
CheckWidth @(_,p) 9 => p

"""
bits = '(*...)'
x = '((10,3),(9,1,()),(*........))'
aligned = '((10,0),(2,2,((0,(1,1,())),(1,(1,1,())))),(..))'
plain = '((10,2),(2,1,((0,(1,1,())),(1,(1,1,())))),(..))'
nested = '((10,0),(2,1,((0,(1,1,((0,(1,1,()))))),(1,(1,1,())))),(..))'
pair_head = 'F s[8] :: [x[2 2],y[2 1]] => '
cases = [('Keep('+x+')',3),('At('+x+')',3),('Size('+x+')',9),('Width('+x+')',9),
         ('At('+bits+')',99),('Size('+bits+')',99),('Width('+bits+')',99),
         ('Size(((),(9,1),()))',99), ('Width(((),(9,1,(),0),()))',99),
         ('Here('+x+')',3), ('Here(((10),(),()))',99),
         ('Edit(('+x+',0))',9), ('Retain('+x+')',3),
         ('At(Body('+x+'))',99), ('At(((),(8,1,()),(........)))',99)]
for lhs,rhs,expected,layout in [
    ('((10,0),(8,1,()),(*.......))','((10,0),(4,1,()),(*...))',(1,0,0,0),('F s[8] :: [x[4], y[4]] => ', 's x', 1)),
    ('((10,0),(4,1,()),(*...))','((10,4),(4,1,()),(*...))',(0,1,1,1),('F s[8] :: [x[4],y[4]] => ', 'x y', 17)),
    ('((10,0),(4,1,()),(*...))','((11,0),(4,1,()),(*...))',(0,1,1,1),None),
    # Equal widths and content, differing only in required alignment or child structure.
    (aligned,plain,(0,1,0,1), (pair_head, 'x y', 0)),
    (nested,plain,(0,1,0,1), ('F s[8] :: [x[2] :: [a[1] :: [b[1]],c[1]],y[2]] => ', 'x y', 0)),
    ('((10,0),(16,1,((0,(3,1,())),(8,(8,1,())))),(...........))',
     '((10,16),(16,1,((0,(3,1,())),(3,(5,1,())),(8,(8,1,())))),(................))',(0,1,0,0), ('F s[32] :: [x[16] :: [a[3],5,b[8]],y[16] :: [m[3],_[5],n[8]]] => ', 'x y', 0)),
    # Same leaves in the layout descriptors, distinct recursive cuts.
    ('((10,0),(4,1,((0,4),(1,2))),(*...))','((10,0),(4,1,((0,4,1),(2))),(*...))',(1,1,0,1),None),
]:
    for predicate,want in zip(('SameSite','SameSize','SameCell','SameForm'),expected):
        a,b = (f'Body({lhs})',f'Body({rhs})') if predicate=='SameForm' else (lhs,rhs)
        if layout:
            head, pair, word = layout
            run_case(head+predicate+' '+pair+'\n'+predicates, [word],
                     result=lambda _:want, writes=lambda _:[])
        cases.append((f'Byte({predicate}({a},{b}))',want))
inspect(cases,rules,target('interpret'))
for pat in ['@p $p','@p #p','$c #c','@p','$c','$(n,_,_)']:
    source = ('Main () => ()\nUnused '+pat+' => ()\n').encode()
    for exe,prefix in [('interpret',b''),('core',b'\n')]:
        execute(target(exe),prefix+source,reject=True)
print('PASS ordinary Core spatial projections, missing fields and exact structure')

# A real construction builds both adjacent and non-contiguous rows.
# Source positions are unary here so addition is ordinary concatenation.
space = (ROOT/'test/examples/Space.vt').read_text()
rules = space + """
HasSite @_ => 1
HasSite _ => 0
Eight $(n,_,_) => Span n
Span (********) => 8
Span _ => 0
"""
left = 'Field((10,()),(*...))'
cases = []
for site,want in [('(10,(****))',1), ('(10,(*****))',0), ('(10,())',0), ('(11,(****))',0), ('()',0)]:
    both = f'Together({left},Field({site},(....)))'
    cases += [(f'HasSite({both})',want),(f'Eight({both})',8),(f'HasSite(Content({both}))',0)]
inspect(cases,rules,target('interpret'))
print('PASS contiguous, gapped, overlapping, foreign and absent sites')

# Numeric leaves are literal atoms even inside nested projection patterns.
# A malformed descriptor in the input falls through. A malformed pattern
# is rejected at definition time, including in an unused helper.
for pattern, want in [('@(_,3)', 1), ('@(_,4)', 0), ('$(9,_,_)', 1),
                      ('$(8,_,_)', 0), ('$(09,_,_)', 0)]:
    rule = f'Pick {pattern} => *\nPick _ => .\n'
    inspect([('Byte(Pick('+x+'))', want)], 'Byte * => 1\nByte . => 0\n' + rule, target('interpret'))
    run_case('F s[16] :: [a,x[9]@3,b] => Pick x\n' + rule,
             [0, 65535], result=lambda _: want, writes=lambda _: [])
for pattern, value, want in [('25', '19', 0), ('019', '19', 0), ('19', '19', 1),
                             ('#(19,7)', '(19,7)', 1), ('#(19,7)', '(19,8)', 0)]:
    rule = f'Pick {pattern} => *\nPick _ => .\n'
    inspect([(f'Byte(Pick({value}))', want)], 'Byte * => 1\nByte . => 0\n' + rule, target('interpret'))
    run_case(f'F x[8] => Pick {value}\n' + rule, [0], result=lambda _: want, writes=lambda _: [])

# Both the whole Cell and any of its subpatterns share one binding domain.
# A width can agree with an alignment, but cannot equal the entire triple.
shared = """
SameNumber $(n,n,_) => *
SameNumber _ => .
SamePart $c $(c,_,_) => *
SamePart _ _ => .
IsPair $(2,_,((0,(1,1,())),(1,(1,1,())))) => *
IsPair _ => .
"""
cases = []
for expr, want in [('SameNumber(x)', 1), ('SameNumber(y)', 0),
                   ('SamePart(x,x)', 0), ('IsPair(x)', 1)]:
    explicit = expr.replace('x', aligned).replace('y', plain)
    cases.append((f'Byte({explicit})', want))
    run_case(pair_head + expr + '\n' + shared, [0, 255], result=lambda _: want, writes=lambda _: [])
inspect(cases, 'Byte * => 1\nByte . => 0\n' + shared, target('interpret'))

# A projected item keeps the same boundary after a fixed prefix or a newline.
tail = '(0,(10,3),(9,1,()),(*........))'
inspect([('CellTail('+tail+')', 9), ('WidthTail('+tail+')', 9), ('OffsetTail('+tail+')', 3)], """
CellTail ((_) $c) => Width c
Width (n,_,_) => n
WidthTail ((_) $(n,_,_)) => n
OffsetTail ((_) @(_,p)) => p
""", target('interpret'))
for field, body, want in [('$c', 'Width(c)', 9), ('$(n,_,_)', 'n', 9),
                          ('@(_,p)', 'p', 3), ('#_', '1', 1), ('a :: $c', 'Width(c)', 9)]:
    for items, args in [((field, '_'), 'x,0'), (('_', field), '0,x')]:
        vertical = '(\n    ' + '\n    '.join(items) + '\n)'
        rule = f'Pick {vertical} => {body}\nPick _ => 99\nWidth (n,_,_) => n\n'
        inspect([('Pick(('+args.replace('x', x)+'))', want)], rule, target('interpret'))
        run_case(f'F s[16] :: [x[9]@3] => i32 Pick(({args}))\n' + rule,
                 [0, 65535], result=lambda _: want, writes=lambda _: [])
print('PASS spatial projections after a fixed prefix and in either vertical position')

# Layout remains callable on the right, with no privileged pattern syntax.
for pattern in ('@(_)', '$(_,_)', '$(_,_,_,_)', 'Layout(c) Layout(c)'):
    rule = f'Unused {pattern} => *\n'.encode()
    for goal, main in [('core', b'\nMain () => ()\n'), ('interpret', b'Main () => ()\n'),
                       ('mixed', b'F x[8] => x\n')]:
        execute(target(goal), main + rule, reject=True)
print('PASS decimal atoms, descriptor arity and literal subpatterns across all three entries')

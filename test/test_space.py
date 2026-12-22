"""The same spatial predicates operate on explicit Core and placed Layout data."""
import sys
from test_form import inspect
from support import target, execute, ROOT

sys.path.insert(0, str(ROOT/'source/Layout/test'))
from check_cpu import run_case

predicates = (ROOT/'source/Layout/source/ProjectFields.vt').read_text().split('SameSite\n',1)[1]
predicates = 'SameSite\n' + predicates
rules = predicates + """
Byte * => 1
Byte . => 0
At @p => Offset p
At _ => 99
Offset (_,p) => p
Size $n => n
Size _ => 99
Width Layout((n,_,_)) => n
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
Retain a :: Layout((w,_,_)) => CheckWidth a w
CheckWidth @(_,p) 9 => p

"""
bits = '(*...)'
x = '((10,3),(9,1,()),(*........))'
cases = [('Keep('+x+')',3),('At('+x+')',3),('Size('+x+')',9),('Width('+x+')',9),
         ('At('+bits+')',99),('Size('+bits+')',99),('Width('+bits+')',99),
         ('Here('+x+')',3), ('Here(((10),(),()))',99),
         ('Edit(('+x+',0))',9), ('Retain('+x+')',3),
         ('At(Body('+x+'))',99), ('At(((),(8,1,()),(........)))',99)]
for lhs,rhs,expected,layout in [
    ('((10,0),(8,1,()),(*.......))','((10,0),(4,1,()),(*...))',(1,0,0,0),('F s[8] :: [x[4], y[4]] => ', 's x', 1)),
    ('((10,0),(4,1,()),(*...))','((10,4),(4,1,()),(*...))',(0,1,1,1),('F s[8] :: [x[4],y[4]] => ', 'x y', 17)),
    ('((10,0),(4,1,()),(*...))','((11,0),(4,1,()),(*...))',(0,1,1,1),None),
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
for pat in ['@p $p','@p #p','Layout(c) $c','@p','Layout(c)','$n']:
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
Eight $n => Span n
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
for pattern, want in [('@(_,3)', 1), ('@(_,4)', 0), ('Layout((9,_,_))', 1),
                      ('Layout((8,_,_))', 0), ('Layout((09,_,_))', 0)]:
    rule = f'Pick {pattern} => *\nPick _ => .\n'
    inspect([('Byte(Pick('+x+'))', want)], 'Byte * => 1\nByte . => 0\n' + rule, target('interpret'))
    run_case('F s[16] :: [a,x[9]@3,b] => Pick x\n' + rule,
             [0, 65535], result=lambda _: want, writes=lambda _: [])
for pattern, value, want in [('25', '19', 0), ('019', '19', 0), ('19', '19', 1),
                             ('#(19,7)', '(19,7)', 1), ('#(19,7)', '(19,8)', 0)]:
    rule = f'Pick {pattern} => *\nPick _ => .\n'
    inspect([(f'Byte(Pick({value}))', want)], 'Byte * => 1\nByte . => 0\n' + rule, target('interpret'))
    run_case(f'F x[8] => Pick {value}\n' + rule, [0], result=lambda _: want, writes=lambda _: [])
for pattern in ('@(_)', 'Layout((_,_))'):
    rule = f'Unused {pattern} => *\n'.encode()
    for goal, main in [('core', b'\nMain () => ()\n'), ('interpret', b'Main () => ()\n'),
                       ('mixed', b'F x[8] => x\n')]:
        execute(target(goal), main + rule, reject=True)
print('PASS decimal atoms, descriptor arity and literal subpatterns across all three entries')

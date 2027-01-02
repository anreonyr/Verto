"""Positive programs and malformed inputs with distinct control cases."""
from pathlib import Path
from textwrap import dedent

positive, negative = {}, {}


def src(text, header=''):
    return (header+'\n'+dedent(text).strip()+'\n').encode('ascii')


def ok(name, text, runs, header=''):
    positive[name] = (src(text, header), runs)


def bad(name, text, control, marker=None):
    negative[name] = (src(text), control, marker)


positive['cells'] = ((Path(__file__).parent/'Cells.vt').read_bytes(), {
    b'Tabc': b'NNYY', b'Txxx': b'NNYY', b'T\0\xff\0': b'NNYY', b'Pab': b'abba',
    b'P\x00\xff': b'\0\xff\xff\0', b'F': None, b'A': b'u', b'S': b'z', b'R': b'pqpq',
    b'I': b'i', b'B': b'b', b'U': b'n', b'X': b'x'})
positive['pipeline'] = ((Path(__file__).parent/'Methods.vt').read_bytes(), {b'AB': b'BD', b'zz': b'zD'})
ok('identity-file', '''
    Main _ => Read !Apple
    Read ?Apple => ['A']
''', {b'': b'A'})
ok('identity-forward', '''
    Main _ => Read ?Apple
    Read !Apple => ['A']
''', {b'': b'A'})
ok('identity-group', '''
    Main _ => Read [Apple, !Apple, ?Apple]
    Read [x, x, x] => ['A']
''', {b'': b'A'})
ok('identity-separate', '''
    Main _ => Read [[!Apple], [!Apple]]
    Read [x, x] => ['A']
    Read _ => ['B']
''', {b'': b'B'})
ok('identity-shadow', '''
    Main _ => Read [[!Apple, Apple], ?Apple]
    Read [[x, x], x] => ['A']
    Read [[x, x], _] => ['B']
''', {b'': b'B'}, 'Apple')
ok('identity-prefix', '''
    Main _ => Read Apple
    Read !Apple
        => ['A']
        => ['B']
''', {b'': b'A'})
ok('name-and-binder', '''
    Main [Apple] => Match [Apple, ?Apple]
    Match [x, ?Apple] => [x]
''', {b'z': b'z'}, 'Apple')
ok('right-associated', '''
    Main x => Outer Middle Inner x
    Outer [x] => [x, x]
    Middle x => [x]
    Inner [x, _] => x
''', {b'xy': b'xx', b'': None})
ok('backward-and-prefix', '''
    Main [c] => [Class c]
    Class
        'A' <=
            'x'
            'y'
        'z' => 'B'
        _ => 'C'
''', {b'x':b'A', b'y':b'A', b'z':b'B', b'f':b'C'})
ok('atom-symbols', '''
    Main _ => [Dist [., *], Dist ['5', (*.*.**..)], Dist ['5', "5"]]
    Dist [x, x] => 'Y'
    Dist _ => 'N'
''', {b'': b'NYN'})
ok('comments-and-bits', '''
    ;; outside " strings & and -> are ignored
    Main _ => Tag ["//&-><-;;|", '&', '|', (.*.*)] ;; " <- !X
    Tag ["//&-><-;;|", '&', '|', [., *, ., *]] => ['Y']
''', {b'': b'Y'})
ok('match-observation', '''
    Main xs =>
        y <- Fail ~
        ignored <- ~
        [a, b] <- xs
        [a, b]
    Fail [_] => 'x'
''', {b'xy': b'xy', b'': b''})
ok('selected-failure', '''
    Main x => Select x
    Select [a : rest] =>
        [b] <- rest
        Fault b
    Select _ => ['N']
    Fault ~ => ['F']
''', {b'': b'N', b'A': b'', b'AB': None, b'ABC': b''})
ok('binding-outcome', '''
    Main xs => Check (Run xs)
    Run ['M'] =>
        [*, .] <- [., Fault ~]
        "taken"
    Run ['F'] =>
        [*, .] <- [*, Fault ~]
        "taken"
    Run ['R'] =>
        [x, x] <- [., *]
        "taken"
    Run ['E'] => ~
    Run ['X'] => [.]
        [*] => "taken"
    Run ['U'] =>
        x <- Fault ~
        "unused"
    Run _ => "outer"
    Check ~ => "empty"
    Check x => x
    Fault [_] => ~
''', {b'M': b'empty', b'F': None, b'R': b'empty', b'E': b'empty',
      b'X': None, b'U': b'unused', b'?': b'outer'})
ok('local-exhaustion', '''
    Main xs => xs
        [a] => [a]
''', {b'X': b'X', b'': None, b'XY': None})
ok('local-priority', '''
    Main [x] => [x, Fail ~]
        ['a', _] => ['Y']
        [_, ~] => ['N']
    Fail [_] => 'z'
''', {b'a': b'Y', b'b': None})
ok('simple-alias-edit', '''
    Main x => Turn [x, 'Y']
    Turn whole :: [one, two] => Flatten (whole { one => two, two => one })
    Flatten [c, rest] => [c : rest]
''', {b'x': b'Yx', b'': b'Y'})
ok('nested-capture', '''
    Main xs => Visit [['A', 'B'], xs]
    Visit state :: [[a, b], tail] => tail
        ~ => Out (state { a => 'C' })
        [c : rest] => rest
            ~ => Out (state { a => b, b => c })
            _ => Out (state { b => a })
    Out [[x, y], _] => [x, y]
''', {b'':b'CB', b'D':b'BD', b'xy':b'AA'})
ok('role-shape', '''
    Main [x, y] =>
        normal <- [x, y]
        cell <- Cell { x y }
        [Site normal, Site cell, Len (#normal), Len (#cell)]
    Site &s => s
    Site _ => '-'
    Len [_,_,_,_,_,_,_,_,_,_,_,_,_,_,_,_] => '2'
    Len _ => '1'
''', {b'xy': b'-x21'})
ok('literal-pattern-projection', '''
    Main [a, b] => Choose (Cell { a b })
    Choose #'Z' => ['F']
    Choose &'X' => ['S']
    Choose _ => ['N']
''', {b'XZ':b'F', b'XX':b'S', b'YZ':b'F', b'XY':b'S', b'ZZ':b'F', b'YY':b'N'})
ok('form-of-tree', '''
    Main _ => Inspect [[., *], [~, .]]
    Inspect #[., *, .] => "CBA"
''', {b'': b'CBA'})
# Extract the private tag through a real Cell. A delayed payload must
# expose a pair before either projection can follow its second edge.
ok('cell-boundary', '''
    Main input => Use [input, Cell { ~ ~ }]
    Use [input, [tag : _]] => Select [input, tag]
    Select [~, t] => Match [[t], t]
    Select [['D'], t] => Match [[t : *], [t, *]]
    Select [['C'], t] => Match [[t, Fault ~ : 'A'], 'A']
    Select [['E'], t] => Match [[t, ~], ~]
    Select [['I'], t] => Site [t]
    Select [['T'], t] => Site [t : *]
    Select [['R'], t] => Match [[t : Delay ~], 'A']
    Select [['Q'], t] => Match [[t : Fault ~], 'A']
    Select [['P'], t] => Same [# [t], t]
    Select [['N'], t] => Match [[[t, . : *]], [t, ., *]]
    Select [['B'], t] => Match [[t : Delay *], t]
    Select [['S'], t] => [& [t, 'S' : Fault ~]]
    Select [['W'], t] => Same [[t, ~ : 'W'], Cell { ~ 'W' }]
    Select [['X'], t] => [& [t]]
    Delay ~ => [Fault ~ : 'A']
    Delay * => ~
    Site &s => "Y"
    Site _ => "N"
    Match [#a, a] => "Y"
    Match _ => "N"
    Same [a, a] => "Y"
    Same _ => "N"
    Fault [_] => ~
''', {b'': b'Y', b'D': b'Y', b'C': b'Y', b'E': b'Y', b'I': b'N', b'T': b'N',
      b'R': b'Y', b'Q': None, b'P': b'Y', b'N': b'Y', b'B': b'Y', b'S': b'S',
      b'W': b'Y', b'X': None})
ok('form-demand', '''
    Main ['T'] => First (# ['A', 'B', Fault ~])
    Main ['C'] => First (# (Cell { (Fault ~) ['A', 'B', Fault ~] }))
    Main ['U'] => Ignore (# [Fault ~])
    Main ['P'] => Probe [., *, Fault ~]
    Main ['Z'] => Equal [# [~, [~]], ~]
    Main ['O'] => Equal [# [[~, .], ~], .]
    Main ['M'] => Equal [# [[~, .], [*, ~]], [., *]]
    First [x : _] => [x]
    Ignore _ => "ok"
    Probe #[. : _] => "first"
    Equal [x, x] => "Y"
    Equal _ => "N"
    Fault [_] => ~
''', {b'T': None, b'C': b'A', b'U': b'ok', b'P': None, b'Z': b'Y', b'O': b'Y', b'M': b'Y'})
ok('projected-alias', '''
    Main [a,b] =>
        c <- Cell { a b }
        [One c, Two c, Three c]
    One x :: &s => Assert [s, &x]
    Two x :: #f => Assert [f, #x]
    Three x :: Cell { s f } => Assert [x, Cell { s f }]
    Assert [x, x] => 'Y'
    Assert _ => 'N'
''', {b'AB': b'YYY'})
ok('form-branches', '''
    Main [a, b, c] => Inspect (Cell { ~ [[a, b], c] })
    Inspect #[[a, b], c] => [a, b, c]
    Inspect _ => ['N']
''', {b'xyz': b'xyz'})
ok('version-equality', '''
    Main [x, y] =>
        a <- Cell { 'a' x }
        b <- Cell { 'b' x }
        c <- a { # => y }
        [Site [a,b], Form [a,b], Whole [a,b], Site [a,c], Form [a,c], Whole [a,c], #a, #c]
    Site [&u, &u] => 'Y'
    Site _ => 'N'
    Form [#u, #u] => 'Y'
    Form _ => 'N'
    Whole [u, u] => 'Y'
    Whole _ => 'N'
''', {b'XY': b'NYNYNNXY', b'XX': b'NYNYYYXX'})
ok('no-old-read', '''
    Main xs =>
        cell <- Cell { 's' (Fault xs) }
        new <- cell { # => 'n' }
        [#new, &new]
    Fault [x] => x
''', {b'': b'ns', b'AB': b'ns'})
ok('no-site-read', '''
    Main xs =>
        cell <- Cell { (Fault xs) 's' }
        new <- cell { & => 'n' }
        [#new, &new]
    Fault [x] => x
''', {b'': b'sn', b'AB': b'sn'})
ok('failed-content', '''
    Main xs =>
        cell <- Cell { 'a' (Fault xs) }
        [#cell]
    Fault [x] => x
''', {b'': None, b'x': b'x'})
ok('ignored-projections', '''
    Main xs => Test (Cell { (Fault xs) (Fault xs) })
    Test #x => ['Y']
    Fault [x] => x
''', {b'':b'Y'})
ok('nested-form', '''
    Main ['N', c] => Nested (Cell { ~ [Cell { ~ c }] })
    Main ['D', c] => Direct (Cell { ~ (Cell { ~ c }) })
    Main ['R', a, b] => Repeat (Cell { ~ [Cell { ~ a }, b] })
    Main ['U', a, b] => Update (Cell { ~ [[a, b]] })
    Main ['L', a, b] => Later (Cell { ~ [[a, b]] })
    Main ['P', a, b] => Preserve (Cell { ~ [[a, b]] })
    Main ['W', a, b] => Whole (Cell { ~ [a, b] })
    Nested #[#x] => [x]
    x _ => 'X'
    Direct ##x => [x]
    Repeat #[#x, x] => "Y"
    Repeat _ => "N"
    Update #[w :: [a, _]] => w { a => 'P' }
    Later #[w :: [a, _]] => ~
        ~ => w { a => 'P' }
    Preserve #[w :: [a, #b]] => w { a => 'P' }
    Whole #(w :: [a, b]) => w { a => b, b => a }
''', {b'NK': b'K', b'DK': b'K', b'RKK': b'Y', b'RKL': b'N', b'UKL': b'PL',
      b'LKL': b'PL', b'PKL': b'PL', b'WKL': b'LK'})
bad('nested-form-shadow', 'Main x => x\n    #[#x] => ~', 'nested-form')
bad('nested-form-no-inverse', 'Main w :: [##x] => w { x => ~ }', 'nested-form')
bad('empty-string-tail', 'Main x => [x : ("")]', 'identity-file')
ok('form-application', '''
    Main x => Get (Cell { 'a' First x })
    Get c => [#c]
    First [x : _] => x
''', {b'XY': b'X'})
ok('tree-site-empty', '''
    Main [v] =>
        a <- Cell { ~ v }
        ~ <- &a
        b <- a { & => [~ : v] }
        [~ : s] <- &b
        [s, #b, #a]
''', {b'B': b'BBB'})
ok('project-edits', '''
    Main [c] =>
        new <- Cell { 'a' 'b' }
        newer <- new { # => &new, & => c }
        [#new, &new, #newer, &newer]
''', {b'C': b'baaC'})
ok('swap-three', '''
    Main [op, x, y] =>
        start <- State { right => Cell { 'B' y }, left => Cell { 'A' x } }
        start -> Switch op -> Show
    @State [left, right]
        Switch 'F' => $ { #left => #right, #right => #left }
        Switch 'S' => $ { &left => &right, &right => &left }
        Switch 'C' => $ { left => right, right => left }
        Switch _ => $
        Show => [&left, #left, &right, #right]
''', {b'FXY': b'AYBX', b'SXY': b'BXAY', b'CXY': b'BYAX', b'NXY': b'AXBY'})
ok('template-binder', '''
    Main xs => State { x => 'X', y => 'Y' } -> Step xs -> Read
    @State [x,y]
        Step [a : rest] => rest
            ~ => $ { y => a }
            _ => $ { y => x, x => y }
        Step _ => $
        Read => [x,y]
''', {b'': b'XY', b'Z': b'XZ', b'zw': b'YX'})
ok('structural-receiver', '''
    Main [x, y] =>
        p <- Pair { second => y, first => x }
        q <- Other { left => x, right => y }
        [Same [p, q], Same [p, [x, y]], Same [q -> Keep, p],
         Same [[x, y] -> Turn, [y, x]], Same [q -> Turn, [y, x]]]
    @Pair [first, second]
        Keep => $
        Turn => [second, first]
    @Other [left, right]
        Flip => [right, left]
    Same [x, x] => 'Y'
    Same _ => 'N'
''', {b'AB': b'YYYYY', b'AA': b'YYYYY', bytes([0,255]): b'YYYYY'})
ok('method-pattern', '''
    Main [key : xs] => xs -> Matches key
    @Pair [a, b]
        Matches a => [b]
        Matches _ => "N"
''', {b'AAB': b'B', b'BAB': b'N', b'AA': None, b'ABCD': None})
ok('partial-ordinary', '''
    Main [which, x] => Read [which, x { # => 'F' }, x { & => 'S' }]
    Read ['F', a, _] => [#a]
    Read ['S', a, _] => [&a]
    Read ['B', _, a] => [&a, #a]
''', {b'FX': b'F', b'SX': None, b'BX': b'SX'})
ok('edit-path', '''
    Main ['I', a] => Out (Inner [[a], a])
    Main ['L', a] => Out (Left [[a], a])
    Main ['R', a] => Out (Right [a, [a]])
    Main ['T', a] => Out (Turn [a, [a]])
    Main ['A', a] => Alias [a, a]
    Inner w :: [part :: [x], x] => w { x => 'B' }
    Left w :: [part :: [x], x] => w { part => ['C'] }
    Right w :: [x, part :: [x]] => w { part => ['C'], x => 'B' }
    Turn w :: [x, part :: [x]] => w { x => 'B', part => ['C'] }
    Alias w :: [first :: x, x] => w { x => 'B' }
    Out [[a], b] => [a, b]
    Out [a, [b]] => [a, b]
''', {b'IA': b'BA', b'LA': b'CA', b'RA': b'BC', b'TA': b'BC', b'AA': b'AB'})
ok('disjoint-nested', '''
    Main [a,b] => Out (Edit [[a], b])
    Edit w :: [part :: [x], y] => w { part => [y], y => x }
    Out [[x],y] => [x,y]
''', {b'AB': b'BA', b'AA': b'AA'})
ok('edit-owner', '''
    Main ['P', a, b] => Turn (Cell { ~ [a, b] })
    Main ['L', a, b] => [a, b]
        w :: [x, y] => w { x => y }
    Main ['T', a, b] => w { x => b, y => a }
    Main ['C', a, b] =>
        w <- Fault ~
        c <- w { & => a, # => b }
        [&c, #c]
    Turn #(w :: [x, y]) => w { x => y, y => x }
    @w [y, x]
    Fault [_] => ~
''', {b'PAB': b'BA', b'LAB': b'BB', b'TAB': b'AB', b'CAB': b'AB'})
bad('edit-owner-conflict', """
    Main [a] => E (Cell { ~ [[a], a] })
    E #(w :: [part :: [x], x]) => w { part => 'C', x => 'B' }
    @w [part, x]
""", 'edit-owner')
bad('edit-owner-unknown', 'Main w :: [x] => w { y => x }\n@w [y]', 'edit-owner')

ok('cell-prefix', '''
    Main ['S', a, b] => Site (Cell { a b })
    Main ['F', a, b] => Form (Cell { a b })
    Main ['M', a, b] => Mix (Cell { (Cell { a b }) b })
    Main ['L', a, b] => Label (Cell { a b })
    Site Cell { ##x f } => [x, f]
    Form Cell { s ##x } => [s, x]
    Mix Cell { &#x f } => [x, f]
    Label Cell { s :: #x f } => [s, x, f]
''', {b'SAB': b'AB', b'FAB': b'AB', b'MAB': b'AB', b'LAB': b'AAB'})
bad('cell-prefix-missing-form', 'Main Cell { ##x } => x', 'cell-prefix')

ok('same-root', '''
    Main xs => Turn (Cell { ~ xs })
    Turn #(w :: (q :: [x, y])) =>
        [a, b] <- w { x => y, y => x }
        [c, d] <- q { y => x, x => y }
        [a, b, c, d]
''', {b'AB': b'BABA', b'AA': b'AAAA'})
bad('same-root-no-inverse', 'Main w :: (q :: #[x]) => w { x => ~ }', 'same-root')
ok('method-name-shadow', '''
    Main [Read] => Box { value => Read } -> Read
    @Box [value]
        Read => [value]
''', {b'A': b'A'})
ok('operator-without-spaces', '''
    Main xs=>
        [x,y]<-xs
        z<-Cell{ x y }
        [&z,#z]->Get
    @Data [a,b]
        Get=>[b,a]
''', {b'AB':b'BA'})
ok('site-alias', '''
    Main [x] =>
        c <- Cell { [~ : x] x }
        s <- &c
        t <- &c
        copy <- Cell { t 'Z' }
        [Same [s,t], Same [s,&copy], #c, #copy]
    Same [x,x] => 'Y'
    Same _ => 'N'
''', {b'y': b'YYyZ'})

ok('explicit-stream', '''
    Platform ~ => ~
    Main [c] => Registers { left => c, right => 'X' } -> View
    @Registers [left, right]
        View => [right, left]
''', {b'B':b'XB', b'Z':b'XZ'})
ok('nil-form', '''
    Main xs =>
        a <- Cell { xs ~ }
        b <- Cell { ~ [~] }
        [Same [#a,~], Same [#a,#b], Same [#b,[~]], Same [&b,~]]
    Same [x,x] => 'Y'
    Same _ => 'N'
''', {b'':b'YNYY', b'ABC':b'YNYY'})
ok('nested-roles', '''
    Main [x,y] =>
        a <- Cell { [x : y] (Cell { y x }) }
        b <- Cell { &a #a }
        Cell { [p : q] Cell { s f } } <- b
        [p,q,s,f, & (#a), # (#a)]
''', {b'AB':b'ABBABA', b'\0\xff':b'\0\xff\xff\0\xff\0'})
ok('local-and-outer-fault', '''
    Main xs => See xs
    See [x : tail] =>
        c <- Cell { x Fault tail }
        ~ <- tail
        [#c]
    See _ => ['N']
    Fault [a] => a
''', {b'': b'N', b'q':None, b'qw':b'', b'xyz':b''})
ok('discarded-template-field', '''
    Main xs =>
        w <- State { one => One xs, two => Two xs }
        w -> Overwrite -> Return
    @State [one,two]
        Overwrite => $ { one => 'A' }
        Return => [one]
    One [x] => x
    Two [x,y] => y
''', {b'':b'A', b'Z':b'A', b'ABC':b'A'})
ok('whole-alias-two-projections', '''
    Main [a,b] => Check [Cell { a b }, Cell { a b }, Cell { b a }]
    Check [left :: &x, right :: #y, Cell { y x }] => [#left, &right, y, x]
''', {b'AB':b'BABA', b'ZZ':b'ZZZZ'})
ok('projection-fault-order', '''
    Main [a] => Choose [Cell { a Fault ~ }, Cell { 'z' 'q' }]
    Choose [c :: &'a',_] => [&c]
    Choose [#x,#x] => ['X']
    Choose _ => ['N']
    Fault [_] => 'q'
''', {b'a':b'a', b'b':None})
ok('equality-of-word-and-letter', '''
    Main _ => [Same [(.*),(*.)], Same ['0','5'], Same [(*.*.**..),'5'], Same ["5",'5']]
    Same [x,x] => 'Y'
    Same _ => 'N'
''', {b'':b'NNYN'})
ok('recursive-demand', '''
    Main bytes =>
        start <- Cell { ['P' : 'Q'] (Bad bytes) }
        end <- Rotate [bytes,start]
        [s : t] <- &end
        [s,t]
    Rotate [~, c] => c
    Rotate [[a : more], c] =>
        [s : t] <- &c
        Rotate [more, Cell { [t : s] #c }]
    Bad [~] => 'Z'
''', {b'':b'PQ', b'X':b'QP', b'ab':b'PQ', bytes(range(255)):b'QP'})
ok('input-byte-name', '''
    Main [first : rest] => rest
        [x] => [x,first]
        ~ => [first]
''', {b'Q':b'Q', b'QZ':b'ZQ', b'\x00\xff':b'\xff\x00', b'XYZ':None})
ok('curly-literals', """
    Main _ => [";;", "//", '<', '-', '>', '&', '|', '{', '}']
        [_, _, a, b, c, d, e, f, g] => [a,b,c,d,e,f,g]
""", {b'':b'<->&|{}'})
positive['crlf'] = (b'\r\nMain _ => [(*.....*.)] ;; comment\r\n', {b'': b'A'})
for label, eol in [('lf', b'\n'), ('crlf', b'\r\n')]:
    # The retired opt-in line must never switch the reader.
    negative['reader-' + label] = (eol.join([b'', b'//%v1', b'Main _ => (*.....*.)', b'']), 'crlf', None)

ok('total-edit-dead-value', '''
    Main xs =>
        old <- Fault xs
        replaced <- old { & => 'a', # => 'b' }
        [&replaced, #replaced]
    Fault [x] => x
''', {b'':b'ab', b'long':b'ab'})
ok('total-edit-lexical', '''
    Main xs => xs
        [cell] => Read (cell { & => 'p', # => 'v' })
        _ => ~
    Read (Cell { s f }) => [s,f]
''', {b'F':b'pv',b'':b''})

for title, text, ctrl in [
    ('nonexistent-owner', "Main _ => [# (gone { & => 'a', # => 'b' })]", 'total-edit-dead-value'),
    ('nonexistent-unused-owner', "Main x => x\nUnused _ => gone { # => ., & => * }", 'total-edit-dead-value'),
    ('sibling-owner', "Main xs => xs\n    [a] => [a]\n    _ => a { & => 's', # => 'a' }",'total-edit-lexical'),
    ('rule-as-owner', "Main _ => Other { & => ~, # => * }\nOther x => x",'total-edit-lexical'),
    ('empty-cell','Main _ => Cell {}','cells'),
    ('missing-form','Main x => Cell { x }','cells'),
    ('three-literals','Main _ => Cell { * . ~ }','cells'),
    ('wrong-cell-comma','Main _ => Cell { *, . }','cells'),
    ('empty-edit','Main x => x {}','simple-alias-edit'),
    ('unowned-field','Main x => #x => x','cells'),
    ('replaced-twice','Main x => x { # => *, # => . }','project-edits'),
    ('name-once','Main _ => Read [!Apple,!Apple]\nRead _ => ~','identity-group'),
    ('unknown-name','Main x => ?Gone','identity-forward'),
    ('unknown-method','Main x => x -> F\nF y => y','pipeline'),
    ('dollar-outside','Main x => $','template-binder'),
    ('at-projection','Main @x => x','role-shape'),
    ('dollar-as-binder','Main $x => x','role-shape'),
    ('double-slash','Main x => x // comment','comments-and-bits'),
    ('no-assignment','Main x => x = x','match-observation'),
    ('no-bar','Main x => x | x','match-observation'),
    ('unused-bad-name','Main x => x\nOther x => Nosuch','identity-forward'),
    ('unused-shadow','Main x => x\n    x => [(*.....*.)]','local-exhaustion'),
    ('arm-leak','Main x => x\n    [a] => [a]\n    _ => [a]','local-exhaustion'),
    ('local-shadow','Main x =>\n    x <- ~\n    [(*.....*.)]','match-observation'),
    ('empty-binding','Main x =>\n    a <-\n    x','match-observation'),
    ('nested-tail','Main x => [x : (([x]))]','tree-site-empty'),
    ('missing-entry','Foo _ => [(*.....*.)]','identity-file'),
    ('empty-target','Main x => x ->','pipeline'),
    ('bad-target','Main x => x -> Run ~\n@A [a]\n    Run => $','pipeline'),
    ('missing-target-arg','Main x => x -> Run\n@A [a]\n    Run y => $','pipeline'),
    ('duplicate-template','Main x => x\n@A [x]\n@A [y]','pipeline'),
    ('duplicate-field','Main x => x\n@A [x,x]\n    R => $','pipeline'),
    ('missing-field','Main x => A { x => x }\n@A [x,y]','pipeline'),
    ('bad-field','Main x => A { x => x, z => x }\n@A [x,y]','pipeline'),
    ('duplicate-edit','Main x => x -> F\n@A [x]\n    F => $ { x => *, x => . }','pipeline'),
    ('empty-receiver-edit','Main x => x -> F\n@A [x]\n    F => $ {}','pipeline'),
    ('wrong-receiver-edit','Main x => x -> F\n@A [x]\n    F => $ { #notx => * }','pipeline'),
    ('whole-and-part','Main x => x -> F\n@A [x]\n    F => $ { x => x, #x => . }','swap-three'),
    ('method-collision','Main x => x\n@A [x]\n    F => $\n@B [x]\n    F => $','template-binder'),
    ('inconsistent-arity','Main x => x\n@A [x]\n    F => $\n    F [y] => $','template-binder'),
]:
    bad(title, text, ctrl)
# Resolving part must not move x from inside part to the later equality test.
for order, edits in enumerate(("part => ['C'], x => 'B'", "x => 'B', part => ['C']")):
    for depth, pattern in enumerate(("[x]", "[[x]]")):
        bad(f'overlap-repeat-{depth}-{order}',
            "Main w :: [part :: " + pattern + ", x] => w { " + edits + " }", 'edit-path')
bad('hidden-overlap', "Main xs => xs\nUnused w :: [p :: [x], x] => w { p => ~, x => ~ }", 'edit-path')
bad('projection-as-path', "Main w :: [#x, y] => w { x => y }", 'simple-alias-edit')
bad('unknown-slot', "Main x => T { a => x, other => ~ }\n@T [a]", 'structural-receiver')
bad('duplicate-slot', "Main x => T { a => x, a => ~ }\n@T [a]", 'structural-receiver')
bad('earliest-left','Main _ => Tag [!Apple,!Apple,!Pear,!Pear]\nTag _ => ~','identity-group',65)
bad('earliest-right','Main _ => Tag [!Pear,!Pear,!Apple,!Apple]\nTag _ => ~','identity-group',80)
bad('incomplete-body','Main x => x\n    [x1] =>','local-exhaustion',21)
bad('missing-parent','Main x =>\n    _ => [(*.....*.)]','local-exhaustion',70)


def characters(image, compiler, run):
    escape={10:b'n',9:b't',13:b'r',0:b'0',39:b"'",92:b'\\',34:b'"'}
    def literal(i):
        return b"'" + (b'\\'+escape[i] if i in escape else bytes([i])) + b"'"
    def source(items):
        return b'\n;; characters\r\nMain _ => ['+b', '.join(items)+b'] ;; "//\r\n'
    for start in range(0,128,12):
        expected=bytes(range(start,min(128,start+12)))
        char=run(compiler,source([literal(i) for i in expected]))
        bits=run(compiler,source([('('+format(i,'08b')[::-1].translate(str.maketrans('01','.*'))+')').encode() for i in expected]))
        if char!=bits or char[0]:
            raise ValueError(('v2 ASCII constant encoding',start))
        image.write_bytes(char[1])
        if run(image,b'')!=(0,expected,-1):
            raise ValueError(('v2 ASCII output',start))
    for broken in [b"''",b"'ab'",b"'\\q'",b"'\\'",b"'\n'",b"'a",b"'\xc3\xa9'"]:
        if run(compiler,source([broken]))[:2]!=(1,b''):
            raise ValueError(('invalid literal accepted',broken))
    print('PASS v2 ASCII, 128 character and bit-string pairs, identical images, 7 invalid controls')


def verify(image, compiler, run):
    from native import MAGIC
    characters(image, compiler, run)
    executions = 0
    for name, (program, runs) in positive.items():
        status, code, marker = run(compiler, program)
        if status or not code.startswith(MAGIC):
            raise ValueError('compile', name, marker)
        image.write_bytes(code)
        for inp, expected in runs.items():
            status, actual, marker = run(image, inp)
            if (status, actual) != ((1, b'') if expected is None else (0, expected)):
                raise ValueError('execute', name, inp, expected, status, actual[:100], marker)
            executions += 1
    for name, (program, control, marker) in negative.items():
        status, _, observed = run(compiler, program)
        if not status or control not in positive or (marker is not None and marker != observed):
            raise ValueError('reject', name, control, status, observed, marker)
    print('PASS language', len(positive), 'programs,', executions, 'executions,',
          len(negative), 'rejections with valid controls')

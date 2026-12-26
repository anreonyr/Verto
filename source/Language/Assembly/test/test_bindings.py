"""Exercise public references with the same packet in both execution paths."""
from support import ROOT
from packets import check, module, project


def aliases():
    # Select only two exports of the real source. Rev must still reach Turn.
    sequence = (ROOT / 'source/Library/Sequence/source/Operations.vt').read_text()
    files = [('Sequence', sequence), ('App', 'Run () => Flip (65,66,67)')]
    lib = module('Sequence', 'Rev Cat', atoms='Yes No Same Deeper Less')
    direct = module('App', 'Run', (('Sequence', 'Rev', 'Flip'),))
    via = module('Text', 'Reverse', (('Sequence', 'Rev', 'Reverse'),), files=())
    client = module('App', 'Run', (('Text', 'Reverse', 'Flip'),))
    ref = check('direct', project(direct, lib), files, b'CBA')
    for public in ['Rev', 'Rev Cat', 'Cat Rev']:
        provider = module('Sequence', public, atoms='Yes No Same Deeper Less')
        image = check('Rev -> Reverse -> Flip', project(client, via, provider), files, b'CBA')
        assert image == ref, 'A different public interface changed the actual rules'
    # The entry itself may be an alias. No synthetic forwarding rule exists.
    check('public entry', project(via, lib, entry=('Text', 'Reverse')),
          files[:1], b'cba', b'abc')
    check('private Turn', project(module('App', 'Run', (('Sequence', 'Turn', 'Flip'),)), lib),
          files, None)


def instance_keys():
    # The declaration follows a reference to it. Neither source position nor
    # the spelling is sufficient when two instances read the same fragment.
    impl = 'Value () => Tag\nDeclare () => !Tag'
    files = [('Lib', impl), ('App', "Run () => Test Get ()\nTest x :: ?Alias => (89)\nTest _ => (78)")]
    left = module('Left', 'Value Tag', files=('Lib',))
    right = module('Right', 'Value Tag', files=('Lib',))
    via = module('Text', 'Alias', (('Left', 'Tag', 'Alias'),), files=())
    for owner, answer in [('Left', b'Y'), ('Right', b'N')]:
        app = module('App', 'Run', ((owner, 'Value', 'Get'), ('Text', 'Alias')))
        check(owner, project(app, via, left, right), files, answer)
    check('data entry', project(via, left, entry=('Text', 'Alias')), files[:1], None)


def unused_bindings():
    app = module('App', 'Run')
    files = [('App', 'Run () => (65)'), ('Lib', 'Value () => 65')]
    lib = module('Lib', 'Value')
    for public, imported in [('Missing', ()), ('Alias', (('Lib', 'Missing', 'Alias'),)),
                             ('', (('Lib', 'Missing', 'Alias'),))]:
        text = module('Text', public, imported, files=())
        check('unused invalid binding', project(app, text, lib), files, None)
    a = module('A', 'X', (('B', 'Y', 'X'),), files=())
    b = module('B', 'Y', (('A', 'X', 'Y'),), files=())
    check('unused pure alias cycle', project(app, a, b), files[:1], None)


def name_boundaries():
    # This losing encoding is an experiment, not the compiler's byte format.
    def shortest(name):
        return ''.join(format(byte, 'b')[::-1] for byte in name)
    assert shortest(b'X1c') == shortest(b'Xq1')
    lib = module('Lib', 'X1c Xq1')
    app = module('App', 'Run', (('Lib', 'Xq1 X1c'),))
    files = [('Lib', 'X1c () => 65\nXq1 () => 66'),
             ('App', 'Run () => (X1c (),Xq1 ())')]
    check('byte boundaries', project(app, lib), files, b'AB')


def leaf_identity():
    # A tag's public spelling and its declaration are different inputs.
    body = """Run () => (
    Same(09,9)
    Same(0,())
    Same(19,(1,9))
    Same(65,"A")
    Same("A",(*.....*.))
    Same(Tag,"Tag")
    Accept Tag
    Accept "Tag"
    Accept (Tag)
)
Same (#v,#v) => 89
Same (_,_) => 78
Accept ?Tag => 89
Accept _ => 78
Declare () => !Tag
"""
    check('leaf identity', project(module('App', 'Run')), [('App', body)], b'NNNNYNYNN')


def components():
    files = [('Body','Run () => (65)')]
    # The flat packet and the demand path share the same project alphabet.
    # A minus on a path is not the sign of a source-level number.
    for owner in ('Kit/X09', 'Kit/-9Demo', 'A-B/_Z_9', '9', 'X/9', 'X/Y/', '/X', 'X//Y',
                  '_', 'X/_', 'X/?Tag', 'A+B', 'X/../Y'):
        ok = owner in ('Kit/X09', 'Kit/-9Demo', 'A-B/_Z_9')
        unit = module(owner, 'Run', files=('Body',))
        check('component ' + owner, project(unit, entry=(owner, 'Run')), files,
              b'A' if ok else None)
    for name in ('9','09','9Tag','-9','!Tag','?Tag'):
        consumer = module('App','Run',(('Lib','Value',name),))
        check('alias ' + name, project(consumer,module('Lib','Value')),
              [('App','Run () => (65)'),('Lib','Value () => 65')],None)


def order():
    text = module('Text','Reverse',(('Lib','Rev','Reverse'),),files=())
    app = module('App','Run',(('Text','Reverse','Flip'),))
    first = 'Rev () => (65)'
    fallback = 'Rev _ => (66)'
    for branches, expected in [([first,fallback], b'A'), ([fallback,first], b'B')]:
        for exports in ('Rev Other', 'Other Rev'):
            lib = module('Lib',exports)
            check('definition order through two aliases', project(lib, text, app),
                  [('Lib','\n'.join(branches+['Other () => ()'])),('App','Run () => Flip ()')],
                  expected)


components()
order()
aliases()
instance_keys()
unused_bindings()
name_boundaries()
leaf_identity()
print('PASS direct and indirect bindings, shared identity, unused references and byte boundaries')

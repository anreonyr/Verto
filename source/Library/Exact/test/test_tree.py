from itertools import product
from pathlib import Path
from core_helpers import check


def comparisons():
    # The equivalence under test includes literal boundaries, so call the
    # ordinary recursive predicate instead of using Form as a tree oracle.
    exact = ((Path('../source/Compare.vt')).read_text() +
             "\nDeclareYes () => !Yes\nDeclareNo () => !No\n"
             "Score ?Yes => 89\nScore ?No => 78\n")
    check('Main () => (Score(SameTree((),(()))),Score(SameTree(*,(*))),'
          'Score(SameTree((*...),((*.),(..)))),Score(SameLength((),(()))),'
          'Score(SameLength((()),(7))),Score(SameLength((()),((),()))),'
          'Score(SameTree(((1),2),((1),2))))\n' + exact, b'', b'NNNNYNY')
    print('PASS explicit descriptor boundaries and unary slot counts')
    for x, y in product(('x', '(x,y)', '()', '(*)', '(*.)', '(())'),
                        ('y', '(y,z)', '()', '(.)', '(..*)', '(())')):
        check(f'Main (x,y,z) => Same ({x},{y}) (({x}) ({y}))\n'
              "Same x y => Exact SameTree(x,y)\nExact ?Yes => (65)\n"
              + exact, b'abc', b'A')

    print('PASS 36 comma equivalences')


comparisons()

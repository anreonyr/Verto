"""Compare project images and failure arguments across two versions of CheckTables."""
import argparse
from itertools import product
from pathlib import Path

from scope_order import compare_cases
from common import RELEASE
from completion import packet
from field_order import FIELD, BODIES, ROOTS


def inputs():
    # The first two owners repeat the 64 project cases from field_order.
    # Add valid addresses and errors beyond the first path component.
    owners = ['C!', 'A/1', 'C', 'A/C', 'A/BC!', 'A//C']
    for reverse, owner, body, root in product((False, True), owners, BODIES, ROOTS):
        label = ('other-first' if reverse else 'root-first', owner, body, root)
        yield '|'.join(label), packet(owner, FIELD + BODIES[body], ROOTS[root], reverse)

    # An invalid signature can end at a heap address. Compare its argument,
    # including pending work, instead of interpreting address bytes as text.
    method = FIELD + '    Show => a\n'
    for name, text in {
        'distinct': method + '@U [b]\n    Test => b\n',
        'receiver': method + '@U [b]\n    Show => b\n',
        'arity': method + '    Show x => x\n',
        'arity-and-body': method + '    Show x =>\n',
        'duplicate-and-receiver': method + '@U [b,b]\n    Show => b\n',
        'incomplete-tail': '@T [a,]\n',
        'empty-first': FIELD + '@U []\n',
        'repeated-shape': FIELD + '@T [b]\n',
    }.items():
        for owner in owners:
            yield name+'|'+owner, packet(owner, text)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    args = parser.parse_args()
    compare_cases(args.reference, args.compiler, args.out, dict(inputs()))

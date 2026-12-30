"""Validate unused and competing rules before reachability may drop them."""
import argparse
import json
from pathlib import Path
import subprocess

from common import ROOT, GUEST, R5, FLAGS, RELEASE, digest, record, require, run
from legacy import marked, internal_path


def cases():
    # A list gives runtime checks for a valid ELF. An integer denotes
    # the expected first octet on rejection. None requests only rejection.
    identity = [('X', 'X')]
    main = 'Main x => x'
    for dialect, prefix in [('v2', '\n'), ('v1', '\n//%v1\n')]:
        for name, body, expected in [
            ('empty', '', None),
            ('no-entry', 'Other x => x', None),
            ('identity', main, identity),
            ('valid-unused', main+'\nOther x => x', identity),
            ('unreachable-loop', main+'\nOther x => Other x', identity),
            ('unused-bad-name', main+'\nOther x => Nosuch', 78),
            ('unused-before-entry', 'Other _ => Apple\n'+main, 65),
            ('unused-local-arm', main+'\nOther x => x\n    _ => Nosuch', 78),
            ('invalid-before-no-entry', 'Other _ => Apple', 65),
        ]:
            yield dialect+'-'+name, (prefix+body+'\n').encode('ascii'), expected
        for left, right in [('Apple','Pear'), ('Pear','Apple')]:
            for name, body in [
                ('two-unused', f'Other x => {left}\nLater x => {right}'),
                ('unused-before-alt', f'Other x => {left}\nMain _ => {right}'),
                ('pattern-before-body', f'Other ?{left} => {right}'),
            ]:
                yield dialect+'-'+name+'-'+left, (prefix+main+'\n'+body+'\n').encode('ascii'), ord(left[0])
    for name, rhs, expected in [
        ('unused-edit', 'gone { # => 0, & => 1 }', 103),
        ('unused-local-duplicate', '[!G,!G]', 71),
        ('product-left', '[Apple,Pear]', 65),
        ('product-right', '[Pear,Apple]', 80),
        ('tail', '[x : Pear]', 80),
        ('valid-unused-edit', 'x { # => 0, & => 1 }', identity),
    ]:
        yield name, f'\n{main}\nOther x => {rhs}\n'.encode('ascii'), expected
    old = R5/'work/tests'
    for name in ['Shared', 'Order']:
        yield 'v1-'+name, marked((old/(name+'.vt')).read_bytes()), json.loads((old/(name+'.json')).read_bytes())
    bad = json.loads((old/'Reject.json').read_bytes())
    for key, octet in [('missing binding',110), ('sibling leak',120)]:
        data = bad[key].encode('ascii')
        yield 'v1-'+key, marked(data), octet
        # Leave the historical body intact, outside the entry's reach.
        yield 'v1-unused-'+key, marked(data.replace(b'Main ', b'Main x => x\nOther ', 1)), octet


def packet(owner, fragment, main='Main x => x\n', reverse=False):
    def net(text):
        data = text.encode('ascii')
        return str(len(data)).encode() + b':' + data + b','
    units = ['["Root", ["r"], ~, ~, "Main"]', f'["{owner}", ["s"], ~, ~, ~]']
    if reverse:
        units.reverse()
    script = 'Main ~ => [["Root", "Main"], [' + ', '.join(units) + ']]\n'
    return b'\0' + b''.join(map(net, (script, 'r', main, 's', fragment)))


def project(probe, compiler, vm, pool):
    # UnitRows seeds source paths with the unit's address. A field makes
    # CheckTables observe that address before either competing error.
    table = {}
    prefix = '@T [a]\n'
    identity, _ = run(compiler, b'\nMain x => x\n', vm=vm)
    run(compiler, packet('C', prefix), vm=vm, expect=identity)

    def reject(case, owner, code):
        raw = packet(owner, code)
        _, stats = run(compiler, raw, vm=vm, status=1, expect=b'')
        path = internal_path(probe, compiler, raw, stats)
        table[case] = dict(source=digest(raw), marker=stats['marker'], path=path)
        return path[-1]

    bad = reject('owner', 'C!', prefix)
    require(bad >= pool+65536 and (bad-pool)%256 == 0, 'expected an internal diagnostic')
    for name, rhs, marker in [
        ('empty-body', 'F x =>\n', 21),
        ('duplicate-name', 'Other _ => !Pear\nSome !Pear => ~\n', 80),
    ]:
        first = reject(name, 'C', prefix+rhs)
        require(first == pool+256*marker, name, 'bad control')
        require(reject(name+'-both', 'C!', prefix+rhs) == bad, name, 'owner must be first')
        require(reject(name+'-without-T', 'C!', rhs) == first, name, 'no first field to check')
    return dict(identity=digest(identity), rejected=table)


def verify(out, compiler=RELEASE, vm=GUEST, reference=None):
    out.mkdir(parents=True, exist_ok=True)
    probe = out/'marker-path'
    subprocess.run(['gcc', *FLAGS, '-DMARKER_PATH', ROOT/'tools/Guest.c', '-o', probe], check=True)
    pool = int.from_bytes(compiler.read_bytes()[216:224], 'little')
    report = dict(compiler=digest(compiler), accepted={}, rejected={}, differences=[])
    for name, src, expected in cases():
        image, stats = run(compiler, src, vm=vm, status=None)
        item = dict(source=digest(src), guest=stats)
        if isinstance(expected, list):
            require(not stats['status'] and image.startswith(b'\x7fELF\x02\x01'), name, stats)
            if reference:
                run(reference, src, vm=vm, expect=image)
            path = out/'example.elf'
            path.write_bytes(image)
            item.update(image=digest(image), runs=[])
            for inp, answer in expected:
                status = int(answer is None)
                _, observed = run(path, inp.encode('latin1'), vm=vm, status=status,
                                  expect=(answer or '').encode('latin1'))
                item['runs'].append(observed)
            report['accepted'][name] = item
        else:
            item.update(expected_octet=expected)
            if stats['status']:
                require(stats['status'] == 1, name, stats)
                require(not image, name, 'partial output')
                path = internal_path(probe, compiler, src, stats)
                item.update(path=path)
                if expected is not None and path[-1] != pool+256*expected:
                    report['differences'].append([name, expected, stats['marker']])
            else:
                report['differences'].append([name, expected, 'ELF'])
            report['rejected'][name] = item
    report['project'] = project(probe, compiler, vm, pool)
    record(out/'result.json', report)
    require(not report['differences'],report['differences'])
    print('PASS', len(report['accepted']), 'valid,', len(report['rejected']), 'rejected,',
          sum(len(r['runs']) for r in report['accepted'].values()), 'executions, 8 project controls')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--vm', type=Path, default=GUEST)
    parser.add_argument('--reference', type=Path)
    args = parser.parse_args()
    verify(args.out, args.compiler, args.vm, args.reference)

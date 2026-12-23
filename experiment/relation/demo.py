"""Inspect the branches produced by a bounded number of relation steps."""
import argparse
import json
from pathlib import Path

from query import HERE, Query, V, decode, seq


def term(t):
    if isinstance(t, list):
        return seq(*(term(x) for x in t))
    if type(t) is int and t >= 0:
        return t
    if isinstance(t, str):
        return V(t.encode()) if t.startswith('?') else t.encode()
    raise ValueError('use JSON arrays, nonnegative integers, strings, or "?name"')


def render(branch):
    names = {}

    def show(t, template=False):
        if isinstance(t, V):
            return '_' if template else names.setdefault(t, f'?{len(names) + 1}')
        if isinstance(t, bytes):
            return json.dumps(t.decode(errors='replace'), ensure_ascii=False)
        if isinstance(t, int):
            return str(t)
        items = []
        while isinstance(t, tuple):
            head, t = t
            items.append(show(head, template))
        tail = '' if t is None else ' | ' + show(t, template)
        return '[' + ', '.join(items) + tail + ']'

    text = show(branch.args) + ' ↔ ' + show(branch.value)
    for call in branch.calls:
        args, result = call.ports
        text += '   待展开 ' + call.name.decode() + show(args) + ' ↔ ' + show(result)
    for miss in branch.exclusions:
        text += '   ' + show(miss.arguments) + ' 不匹配 ' + show(miss.pattern, True)
    return text


def main():
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group()
    src.add_argument('--source', type=Path, default=HERE / 'Add.vt')
    src.add_argument('--resume', type=Path, help='resume a trusted local snapshot')
    p.add_argument('--head', help='entry name, default Add')
    p.add_argument('--args', help='JSON list of arguments')
    p.add_argument('--result', help='JSON result term')
    p.add_argument('--save', type=Path, help='create a snapshot at a new path')
    p.add_argument('--layers', type=int, default=4)
    p.add_argument('--demand', action='store_true', help='only expand forced calls')
    p.add_argument('--plain', action='store_true', help='omit the length check')
    opts = p.parse_args()
    if opts.layers < 0:
        p.error('layers must be nonnegative')
    if opts.head and opts.resume:
        p.error('the snapshot already contains the entry')
    query = Query(opts.plain)
    try:
        if opts.resume:
            state = opts.resume.read_bytes()
            if opts.args is not None or opts.result is not None:
                # An omitted port is fresh even when the other side names a variable.
                args = term(json.loads(opts.args)) if opts.args is not None else V(b'a')
                result = term(json.loads(opts.result)) if opts.result is not None else V(b'r')
                state = query.refine(state, args, result)
        else:
            program = opts.source.read_text()
            head = opts.head or 'Add'
            args = term(json.loads(opts.args or '["?a","?b"]'))
            result = term(json.loads(opts.result or '[1,2,3]'))
            if opts.plain:
                print('纯结构版，不含长度检查器')
            else:
                print('可证外层长度守恒', query.law(program, head))
            state = query.start(program, head, args, result)
    except (ValueError, OSError, RuntimeError) as err:
        p.error(str(err))

    for i in range(opts.layers + 1):
        branches = list(decode(state))
        calls = sum(bool(o.calls) for o in branches)
        guards = sum(bool(o.exclusions) for o in branches)
        print(f'第 {i} 轮，分支 {len(branches)}，仍含调用 {calls}，仍含排除条件 {guards}')
        for branch in branches:
            print('  ' + render(branch))
        if i == opts.layers or not calls:
            break
        after = query.step(state, fork=not opts.demand)
        if state == after:
            print('  本轮状态未变，仍有未展开调用。')
            break
        state = after
    if opts.save:
        with opts.save.open('xb') as f:
            f.write(state)


if __name__ == '__main__':
    main()

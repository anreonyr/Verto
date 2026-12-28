"""Report failed Verto observations on stderr. Build with make diagnostics."""
import argparse
from functools import cached_property
from hashlib import sha256
import os
from pathlib import Path
from subprocess import TimeoutExpired, run
import sys
from tempfile import TemporaryDirectory

from locations import Sources

BUILD = Path(__file__).resolve().parents[1] / 'build'


def execute(image, data, timeout=None):
    return run([BUILD / 'run', image], input=data, capture_output=True, timeout=timeout,
               env=dict(os.environ, VERTO_TRACE='1'))


def inspect(goal, data):
    # A failed auxiliary build must not hide the program's exit status.
    try:
        result = execute(BUILD / (goal + '.elf'), data, timeout=120)
    except TimeoutExpired:
        return b''
    return result.stdout if result.returncode == 0 else b''


def with_sites(goal, data, view, fallback=b''):
    # Labels can contain NUL. The text records to their right cannot.
    result, separator, sites = inspect(goal, view + data).rpartition(b'\0')
    if separator:
        return result, sites
    # The guest validates the entire list before emitting the first byte.
    # An unprintable file key must not hide an otherwise valid label.
    return inspect(goal, fallback + data), None


def key(raw):
    # Each remaining alternative has a 255 prefix. OwnedKey retains
    # the instance address separately from the local head spelling.
    name = raw.lstrip(b'\xff')
    clause = len(raw) - len(name) + 1
    owner = b''
    if name.startswith(b'\xfd'):
        owner, name = name[1:].split(b'\0', 1)
    return owner.decode('ascii'), name.decode('ascii'), clause


def labels(data, *, diagnostic=False):
    """A diagnostic record has a second, independently escaped head."""
    pos = 0

    def field():
        nonlocal pos
        name = bytearray()
        while data[pos:pos+2] != b'\0\0':
            name.append(data[pos])
            pos += 2 if data[pos] == 0 else 1
        pos += 2
        return bytes(name)

    while pos < len(data):
        address = int.from_bytes(data[pos:pos+8], 'little')
        pos += 8
        yield (address, field(), field()) if diagnostic else (address, field())


def tool_labels(goal):
    """Cache only tool addresses. User programs never enter the cache."""
    request = b'\2' + (BUILD / (goal + '.src')).read_bytes()
    digest = sha256(request)
    for image in ('symbols', goal):
        digest.update(sha256((BUILD / (image + '.elf')).read_bytes()).digest())
    path = BUILD / (goal + '.labels')
    try:
        record = path.read_bytes()
        if len(record) > 32 and record[:32] == sha256(digest.digest() + record[32:]).digest():
            return list(labels(record[32:], diagnostic=True))
    except OSError:
        pass
    data = inspect('symbols', request)
    if data:
        try:
            with TemporaryDirectory(dir=BUILD) as tmp:
                cache = Path(tmp) / 'labels'
                cache.write_bytes(sha256(digest.digest() + data).digest() + data)
                cache.replace(path)
        except OSError:
            pass  # Read-only builds can still report the failure.
    return list(labels(data, diagnostic=True))


def nearest(symbols, pc):
    """Return the executing head and any demand preserved by a joined row."""
    for index in range(len(symbols) - 1, -1, -1):
        address, raw, caller = symbols[index]
        if address > pc:
            continue
        # Shared results have no local observation. Never infer an owner
        # from the order of aliases if a trace points into such a block.
        if index and symbols[index - 1][0] == address:
            break
        # Internal projection code has no source head.
        if raw.lstrip(b'\xff').startswith(b'\xfe'):
            break
        return key(raw), key(caller) if caller else None
    return ('', '', 0), None


def qualified(owner, name):
    return f'{owner}.{name}' if owner else name


class Report:
    def __init__(self, path, sources):
        self.path = path
        self.sources = sources
        self.lines = []

    @cached_property
    def src(self):
        return self.sources()

    def add(self, code, message, sites, *, candidates=False):
        # A spelling can have several occurrences. Keep all candidates rather
        # than assigning an arbitrary occurrence to an expanded clause.
        sites = list(dict.fromkeys(sites))
        if not sites:
            self.lines.append(f'{self.path}: {code}: {message}')
        elif candidates or (len(sites) > 1 and code in (
                'unresolved-name', 'unresolved-value', 'missing-site', 'demand-failed',
                'no-rule', 'use', 'call', 'import', 'overlapping-targets', 'unused-target')):
            self.lines.append(f'{self.path}: {code}: {message}')
            for s in sites:
                self.lines.append(f'{s.location()}: candidate: {s.rule}: {s.word}')
        else:
            for s in sites:
                self.lines.append(f'{s.location()}: {code}: {s.rule}: {message}')

    def conflict(self, name, *, writes=False):
        code = 'overlapping-targets' if writes else 'duplicate-declaration'
        detail = f'{name} updated twice' if writes else f'{name} declared more than once'
        groups = list(self.src.conflicts(name, writes))
        if len(groups) == 1:
            for site in groups[0]:
                self.add(code, detail, [site])
        else:
            self.add(code, detail, (site for group in groups for site in group), candidates=True)

    def imports(self, destinations):
        for alias, target, uses, declarations in self.src.aliases(destinations):
            relation = qualified(*alias) + ' -> ' + qualified(*target)
            self.add('import', relation, declarations)
            if uses:
                self.add('use', relation, uses)

    def rejected(self, owner, name, demanded, observer):
        code = 'demand-failed' if demanded else 'no-rule'
        detail = f'no matching clause for {qualified(owner, name)}'
        if observer:
            detail += f', required by {observer}'
        uses = self.src.references(owner, name)
        declarations = self.src.declarations(owner, name)
        # The entry can be invoked implicitly and aliases can call across
        # modules. In either case even a single local use is ambiguous.
        target = (owner, name)
        external = target == self.src.entry or target in self.src.imports
        if declarations and (len(uses) > 1 or external):
            self.add(code, detail, declarations)
            if uses:
                self.add('use', f'possible uses of {name}', uses, candidates=True)
        else:
            self.add(code, detail, uses or declarations)
        self.imports([target])

    def widths(self, data):
        rows = data.decode('ascii').splitlines()
        if not rows:
            return False
        kind, rule, left, *fields = rows[0].split()
        if kind not in ('missing', 'conflict') or len(fields) < 2:
            return False
        facts = [line.split() for line in rows[1:]]
        message = f'{" + ".join(fields)} = {left} bits'
        if kind == 'missing':
            message += ', another independent width constraint is required'
        else:
            message += f', cannot divide into {len(fields)} equal positive integer widths'
        sites = [s for field in fields for s in self.src.find(field, rule=rule, roles='PS')]
        self.add('width-' + kind, message, sites[:1] or self.src.find(rule)[:1])
        for site in sites[1:]:
            self.add('field', f'{site.word} shares this budget', [site])
        for tag, a, b in facts:
            if tag == 'width':
                refs = self.src.find(a, rule=rule, roles='S') or self.src.find(a, rule=rule, roles='P')
                self.add('width', f'{a} = {b} bits', refs)
            elif tag == 'equal':
                refs = self.src.find(a, rule=rule, roles='W')
                self.add('write', f'width({a}) = width({b})', refs or self.src.update_sites())
        return True

    def explain(self, goal, label, observer, arg, demanded, root):
        owner, rule, _ = label
        caller = observer[1]
        if goal == 'run':
            self.rejected(owner, rule, demanded, qualified(*observer[:2]))
            return
        if rule == 'Fallback' and arg:
            unit, name, _ = key(arg)
            # Both the outer result and each tail enter Serialize's first
            # arm. Only the initial observation returns directly to Output.
            nested = not (root and caller == 'Serialize' and observer[2] == 1)
            self.rejected(unit, name, nested, caller)
            return
        if rule in ('Found', 'Repeated', 'Unique', 'PublicBinding', 'Export', 'Atom', 'DecimalStart') and arg:
            name = arg.decode('ascii')
            if rule in ('PublicBinding', 'Export'):
                targets = self.src.missing(name, rule)
                detail = ', '.join(qualified(*target) for target in targets) or name
                declarations = [s for target in targets for s in self.src.declarations(*target)]
                self.add('missing-export', f'no public binding for {detail}', declarations,
                         candidates=len(targets) > 1)
                self.imports(targets)
            elif rule == 'Found':
                refs = self.src.unresolved(name)
                self.add('unresolved-name', f'no binding for {name}', (s for _, s in refs))
                self.imports((unit, s.rule) for unit, s in refs)
            elif rule == 'Repeated':
                self.conflict(name)
            elif rule == 'Unique':
                if caller == 'Changes':
                    self.conflict(name, writes=True)
                else:
                    self.add('duplicate-binding', f'duplicate binding {name}', self.src.find(name))
            else:
                self.add('missing-width' if name.lstrip('-').isdigit() else 'unresolved-value',
                         f'{name} cannot supply bits for this result', self.src.find(name, roles='RV'))
            return
        if rule in ('WriteLocated', 'SeparateWrites', 'Rebuilt') and (updates := self.src.update_sites()):
            if rule == 'WriteLocated':
                self.add('missing-site', 'writeback requires an original storage interval', updates)
            elif rule == 'SeparateWrites':
                self.add('overlapping-targets', 'two writes cover the same input bits', updates)
            else:
                self.add('unused-target', 'target outside this binding or covered by a parent', updates)
            for head in dict.fromkeys(s.rule for s in updates):
                calls = [s for s in self.src.find(head, roles='R') if s.rule != head]
                if calls:
                    self.add('call', f'argument to {head}', calls)
            return
        if rule == 'Serialize':
            self.add('invalid-output', 'expected an atom list ending in ~', self.src.find('Main'))
            return
        self.add('rejected', f'{goal} rejected input in {qualified(owner, rule)}'
                 + (f', required by {caller}' if caller else ''), [])


def failure(goal, path, data, request, stderr):
    trace = next((line for line in stderr.splitlines() if line.startswith(b'verto ')), None)
    if not trace:
        return f'{path}: {goal} failed\n' + stderr.decode('utf-8', 'replace')
    fields = dict(item.split(b'=', 1) for item in trace.split()[1:])
    if fields[b'reason'] == b'output':
        return f'{path}: invalid-output: expected canonical bytes 0..255 and an empty tail'
    if fields[b'reason'] != b'no-rule':
        return f'{path}: {goal} rejected the result'
    # The executed tool's own final request gives its labels. For an emitted
    # program the source packet passed to the compiler is already available.
    sites = None
    if goal == 'run':
        raw, sites = with_sites('symbols', request, b'\3', b'\2')
        symbols = list(labels(raw, diagnostic=True))
    else:
        symbols = tool_labels(goal)
    pc = int(fields[b'pc'])
    site, consumer = nearest(symbols, pc)
    caller_pc = int(fields[b'observer'])
    # A local demand inside a joined row precedes the enclosing stack
    # observer. An unnamed comparison or projection is not an output site.
    if consumer:
        observer = consumer
    elif fields.get(b'output') == b'1':
        observer = ('', 'output', 0)
    else:
        observer, _ = nearest(symbols, caller_pc)
    if not site[1]:
        return f'{path}: {goal} rejected input at PC {pc}'
    arg = fields[b'arg2']
    arg = bytes.fromhex(arg.decode()) if arg != b'-' and goal != 'run' else b''
    layout = goal in ('map', 'mixed')
    evidence = b''
    if layout and (site[1], observer[1]) in (('Modulo', 'AdvanceTo'), ('Drop', 'Divide')):
        evidence, sites = with_sites('widths', data, b'\4')

    def sources():
        if sites is not None:
            return Sources(path, data, sites)
        view = b'\4' if layout else b'\3'
        if not layout and data.startswith((b'\0', b'\1')):
            view = b'\2'
        return Sources(path, data, inspect('origins', view + data))

    report = Report(path, sources)
    if not evidence or not report.widths(evidence):
        demanded = consumer is not None or caller_pc != 0
        report.explain(goal, site, observer, arg, demanded, fields[b'root'] == b'1')
    return '\n'.join(report.lines)


def diagnose(goal, path, data, stdin=b'', names=b''):
    project = data.startswith((b'\0', b'\1'))
    request = data
    if goal in ('core', 'run') and not project:
        request = names + b'\n' + data
    stage = 'core' if goal == 'run' else goal
    result = execute(BUILD / (stage + '.elf'), request)
    if not result.returncode and goal == 'run':
        image = result.stdout
        if data.startswith(b'\1'):
            if not image.startswith(b'\0'):
                return 1, b'', f'{path}: run requires a completed build transcript'
            image = image[1:]
        with TemporaryDirectory() as tmp:
            file = Path(tmp) / 'program.elf'
            file.write_bytes(image)
            stage = 'run'
            result = execute(file, stdin)
    if not result.returncode:
        return 0, result.stdout, ''
    try:
        message = failure(stage, path, data, request, result.stderr)
    except (ValueError, IndexError, KeyError, OSError, StopIteration) as err:
        message = f'{path}: {stage} failed, source information unavailable ({err})'
    return result.returncode, result.stdout, message


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('goal', choices=['map', 'mixed', 'core', 'interpret', 'run'])
    parser.add_argument('source', nargs='?', default='-', help='source or project request')
    parser.add_argument('--input', type=Path, help='standard input file for run')
    parser.add_argument('--names', default='', help='external names for single-file core or run')
    args = parser.parse_args()
    try:
        data = sys.stdin.buffer.read() if args.source == '-' else Path(args.source).read_bytes()
        status, result, message = diagnose(args.goal, args.source, data,
                                          args.input.read_bytes() if args.input else b'',
                                          args.names.encode('ascii'))
    except (OSError, UnicodeError) as err:
        parser.error(str(err))
    sys.stdout.buffer.write(result)
    if message:
        print(message, file=sys.stderr)
    return status


if __name__ == '__main__':
    sys.exit(main())

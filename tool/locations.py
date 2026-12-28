"""Find original spellings for facts reported by Verto. Never evaluate a rule."""
from dataclasses import dataclass
import re

# Work on bytes. In particular, an arrow or name inside a literal or comment
# has no source occurrence in the surrounding rule.
TOKEN = re.compile(rb'//.*|"[^"]*"|=>|<=|::|(?:(?!//|<=)[a-zA-Z0-9_+/%&<>^|;\\-])+|\S')


@dataclass(frozen=True)
class Site:
    file: str
    line: int
    column: int
    rule: str
    word: str
    prior: str
    following: str
    in_result: bool
    head: bool
    scope: tuple

    def write_target(self):
        return bool(self.scope) and self.scope[-1][0] == '{' and (self.following == '=>' or self.prior == '<=')

    def location(self):
        return f'{self.file}:{self.line}:{self.column}'


def scan(filename, data):
    """Index physical text before offside branches and shared prefixes expand."""
    rows = []
    for number, line in enumerate(data.split(b'\n'), 1):
        words = []
        for match in TOKEN.finditer(line):
            raw = match.group()
            if raw.startswith(b'//'):
                break
            words.append((match.start() + 1, raw.decode('ascii', 'replace')))
        if words:
            rows.append((number, len(line[:words[0][0]-1].replace(b'\t', b'    ')), words))
    margin = min((indent for _, indent, _ in rows), default=0)
    rule = ''
    groups = []
    for number, indent, words in rows:
        head = None
        if indent == margin and not groups:
            names = [word for _, word in words]
            head = names.index('<=') + 1 if '<=' in names[:-1] and '=>' not in names else 0
            rule = names[head]
        in_result = bool(head)
        for i, (col, word) in enumerate(words):
            if word in ('=>', '<='):
                in_result = word == '=>'
            yield Site(filename, number, col, rule, word,
                       words[i-1][1] if i else '', words[i+1][1] if i+1 < len(words) else '',
                       in_result or any(g[0] == '{' for g in groups), i == head, tuple(groups))
            if word in ('(', '{', '['):
                groups.append((word, filename, number, col))
            elif word in (')', '}', ']') and groups:
                groups.pop()


def records(packet):
    i = 1
    while i < len(packet):
        start = packet.index(b':', i) + 1
        end = start + int(packet[i:start-1])
        if end < start or packet[end:end+1] != b',':
            raise ValueError('invalid source record')
        yield packet[start:end]
        i = end + 1


class Sources:
    def __init__(self, path, source, origins=b''):
        self.path = path
        self.fragments = {}
        self.projects = {}
        self.imports = {}
        self.bound = set()
        self.exports = set()
        self.entry = ('', 'Main')
        if not origins:
            self.fragments[''] = list(scan(path, source))
            return
        # Packet keys are display names only. Never open paths supplied by a project.
        parts = records(source)
        if source.startswith(b'\1'):
            next(parts)  # requested goal
        script = next(parts)
        files = {}
        for key in parts:
            files[key.decode('ascii')] = next(parts)
        for row in origins.decode('ascii').split('\n'):
            if not row:
                continue
            tag, owner, key, *rest = row.split('\t')
            if tag == 'E':
                self.entry = (owner, key)
            if tag == 'U':
                self.projects[owner] = list(scan(key or path, files[key] if key else script))
                self.fragments[owner] = []
            if tag == 'F':
                self.fragments[owner].extend(scan(key, files[key]))
            if tag == 'I':
                provider, name = rest
                self.imports.setdefault((provider, name), []).append((owner, key))
            if tag in ('D', 'A', 'I'):
                self.bound.add((owner, key))
            if tag == 'X':
                self.exports.add((owner, key))

        # Collect also admits root declarations. A declaration inside a
        # group cannot satisfy a public binding or bind a sibling group.
        for owner, sites in self.fragments.items():
            self.bound.update((owner, s.word) for s in sites if s.prior == '!' and not s.scope)

    def missing(self, name, rule):
        # Export checks a promise against the local bindings. PublicBinding
        # checks the entry and the remote ends of imports against promises.
        if rule == 'Export':
            missing = self.exports - self.bound
        else:
            missing = (self.imports.keys() | {self.entry}) - self.exports
        return sorted(target for target in missing if target[1] == name)

    def find(self, word, owner=None, rule=None):
        groups = self.fragments.values() if owner is None else (self.fragments.get(owner, ()),)
        return [s for sites in groups for s in sites
                if s.word == word and (rule is None or s.rule == rule)]

    def references(self, owner, name):
        # A group's declarations cover its descendants in either order.
        # Each opener is identified by its physical file, line and column.
        sites = self.find(name, owner)
        local = {s.scope[-1] for s in sites if s.scope and s.prior == '!'}
        return [s for s in sites if not s.head and s.prior != '!' and local.isdisjoint(s.scope)]

    def unresolved(self, name):
        return [(owner, s) for owner in self.fragments if (owner, name) not in self.bound
                for s in self.references(owner, name)]

    def declarations(self, owner, name):
        return [s for s in self.find(name, owner) if s.head]

    def conflicts(self, name, writes=False):
        # Root declarations share an instance, even across source fragments.
        # Inner groups and separate update expressions each have their own keys.
        for sites in self.fragments.values():
            groups = {}
            for site in sites:
                if site.word != name:
                    continue
                if writes:
                    if not site.write_target():
                        continue
                elif not (site.head or site.prior == '!'):
                    continue
                groups.setdefault(site.scope, []).append(site)
            for group in groups.values():
                # Multiple clauses of the same head are legal.
                if len(group) > 1 and (writes or any(s.prior == '!' for s in group)):
                    yield group

    def aliases(self, targets):
        """Walk the recorded binding edges backwards, including re-exports."""
        pending = list(targets)
        seen = set(pending)
        while pending:
            remote = pending.pop()
            for local in self.imports.get(remote, ()):
                if local in seen:
                    continue
                seen.add(local)
                pending.append(local)
                owner, alias = local
                use = self.references(owner, alias)
                # Match the key/alias pair. The same spelling can also
                # occur as an export or as an import of another instance.
                project = self.projects[owner]
                decl = [s for i, s in enumerate(project) if i >= 2 and s.word == f'"{alias}"'
                        and project[i-1].word == ',' and project[i-2].word == f'"{remote[1]}"']
                if not decl:
                    matches = [s for s in project if s.word == f'"{alias}"']
                    if len(matches) == 1:
                        decl = matches
                yield local, remote, use, decl

    def update_sites(self):
        return [s for sites in self.fragments.values() for s in sites if s.following == '{']

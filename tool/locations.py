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
    for number, indent, words in rows:
        if indent == margin:
            names = [word for _, word in words]
            rule = names[names.index('<=') + 1] if '<=' in names[:-1] else names[0]
        in_result = False
        for i, (col, word) in enumerate(words):
            if word == '=>':
                in_result = True
            yield Site(filename, number, col, rule, word,
                       words[i-1][1] if i else '', words[i+1][1] if i+1 < len(words) else '', in_result)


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
        self.imports = []
        self.exports = set()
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
            if tag == 'U':
                self.projects[owner] = list(scan(key or path, files[key] if key else script))
                self.fragments[owner] = []
            if tag == 'F':
                self.fragments[owner].extend(scan(key, files[key]))
            if tag == 'I':
                provider, name = rest
                self.imports.append(((owner, key), (provider, name)))
            if tag == 'X':
                self.exports.add((owner, key))

    def find(self, word, owner=None, rule=None):
        return [s for unit, sites in self.fragments.items() if owner is None or unit == owner
                for s in sites if s.word == word and (rule is None or s.rule == rule)]

    def declarations(self, owner, name):
        return [s for s in self.find(name, owner) if s.rule == name and not s.prior]

    def aliases(self, targets):
        """Walk the recorded binding edges backwards, including re-exports."""
        seen = set(targets)
        pending = list(targets)
        while pending:
            dest = pending.pop()
            for local, remote in self.imports:
                if remote != dest or local in seen:
                    continue
                seen.add(local)
                pending.append(local)
                owner, alias = local
                use = self.find(alias, owner)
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

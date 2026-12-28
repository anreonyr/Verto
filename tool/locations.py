"""Map Reader observations back to physical bytes in the supplied files."""
from bisect import bisect_right
from dataclasses import dataclass


@dataclass(frozen=True)
class Site:
    file: str
    line: int
    column: int
    rule: str
    word: str
    role: str
    group: str

    def location(self):
        return f'{self.file}:{self.line}:{self.column}'


class Lines:
    """FragmentsOf inserts a single LF between adjacent fragments."""
    def __init__(self):
        self.starts = []
        self.lines = []
        self.offset = 0

    def append(self, file, data):
        for number, line in enumerate(data.split(b'\n'), 1):
            self.starts.append(self.offset)
            self.lines.append((file, number))
            self.offset += len(line) + 1

    def site(self, offset, *fields):
        index = bisect_right(self.starts, offset) - 1
        return Site(*self.lines[index], offset - self.starts[index] + 1, *fields)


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
    def __init__(self, path, source, origins):
        self.path = path
        self.fragments = {}
        self.projects = {}
        self.imports = {}
        self.bound = set()
        self.exports = set()
        self.entry = ('', 'Main')
        if not origins:
            return
        # Packet names are display keys. Never open a path from the guest.
        lines = Lines()
        if source.startswith((b'\0', b'\1')):
            parts = records(source)
            if source.startswith(b'\1'):
                next(parts)
            files = {'': next(parts)}
            for key in parts:
                files[key.decode('ascii')] = next(parts)
        else:
            owner = ''
            self.fragments[owner] = []
            lines.append(path, source)

        for row in origins.decode('ascii').splitlines():
            tag, *fields = row.split('\t')
            if tag == 'E':
                self.entry = tuple(fields)
            elif tag == 'U':
                owner, project = fields
                self.fragments[owner] = []
                self.projects[owner] = {}
                literals = self.projects[owner]
                lines = Lines()
                descriptor = Lines()
                descriptor.append(project or path, files[project])
            elif tag == 'F':
                _, file = fields
                lines.append(file, files[file])
            elif tag == 'I':
                unit, alias, provider, name = fields
                self.imports.setdefault((provider, name), []).append((unit, alias))
                self.bound.add((unit, alias))
            elif tag == 'A':
                self.bound.add(tuple(fields))
            elif tag == 'X':
                self.exports.add(tuple(fields))
            elif tag == 'Q':
                point, start, stop, prior = fields
                text = files[project][int(start, 2):int(stop, 2)].decode('ascii', 'replace')
                key = literals[prior].word if prior else ''
                literals[point] = descriptor.site(int(point or '0', 2), owner, text, tag, key)
            else:
                start, group, rule, name = fields
                at = int(start or '0', 2)
                if tag in ('H', 'D'):
                    self.bound.add((owner, name))
                self.fragments[owner].append(lines.site(at, rule, name, tag, group))

        # Resolve each expanded arm first. Repeated observations of one
        # position in the same role can now be collapsed.
        for owner, sites in self.fragments.items():
            self.fragments[owner] = list(dict.fromkeys(sites))

    def missing(self, name, rule):
        # Export checks a promise against the local bindings. PublicBinding
        # checks the entry and the remote ends of imports against promises.
        if rule == 'Export':
            missing = self.exports - self.bound
        else:
            missing = (self.imports.keys() | {self.entry}) - self.exports
        return sorted(target for target in missing if target[1] == name)

    def find(self, word, owner=None, rule=None, roles=None):
        groups = self.fragments.values() if owner is None else (self.fragments.get(owner, ()),)
        return [s for sites in groups for s in sites if s.word == word
                and (rule is None or s.rule == rule) and (roles is None or s.role in roles)]

    def references(self, owner, name):
        return self.find(name, owner, roles='R')

    def unresolved(self, name):
        return [(owner, s) for owner in self.fragments if (owner, name) not in self.bound
                for s in self.find(name, owner, roles='RT')]

    def declarations(self, owner, name):
        return self.find(name, owner, roles='H')

    def conflicts(self, name, writes=False):
        for owner in self.fragments:
            groups = {}
            for site in self.find(name, owner, roles='W' if writes else 'HDL'):
                groups.setdefault(site.group, []).append(site)
            for group in groups.values():
                if len(group) > 1 and any(s.role != 'H' for s in group):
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
                matches = [s for s in self.projects[owner].values() if s.word == alias]
                paired = [s for s in matches if s.group == remote[1]]
                yield local, remote, use, paired or matches

    def update_sites(self):
        return [s for sites in self.fragments.values() for s in sites if s.role == 'B']

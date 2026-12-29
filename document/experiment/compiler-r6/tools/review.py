"""Check references in the maintainer's review. No readability score is inferred."""
import csv
import json
from pathlib import Path
import re
import sys

from common import ROOT, RELEASE, SOURCE, digest, record, require
from verify import GATES, HISTORICAL

DOCUMENTS = ['Architecture', 'Runtime', 'Bootstrap', 'Verification', 'Costs']
SOURCE_LINK = re.compile(r'\[(\w+)\]\(\.\./src/([\w./-]+)#L([0-9]+)\)')
REQUIRED = {
    'Main', 'CompilePacket', 'ProgramImage', 'Step', 'Apply', 'Connect', 'Join',
    'Settle', 'Next', 'ReadRows', 'StreamTarget', 'RunStream', 'TakeFirst',
    'ReturnSlot', 'OrderChanges', 'AllocateSlot', 'ForceDelay', 'ReturnPairValue',
    'ShareValue', 'CollectRoots', 'StateDecision', 'ScheduleCopies', 'RetireCopy',
    'CopyRegister', 'RV64I', 'Explanation'
}


def measured_references(folder, files):
    """Confirm the concrete numbers in the reading examples, excluding run-to-run timings."""
    def data(name):
        return json.loads((folder / name).read_bytes())

    counters = data('measure/report.json')['stages']
    closed = data('variants/v2/result.json')['g3']['elf']
    hashes = [digest(SOURCE), digest(RELEASE), counters['g1']['output_sha256'], closed]
    require(all(code in files['Bootstrap'] for code in hashes), 'stale compiler hash')
    require(f'{len(SOURCE.read_bytes()):,}' in files['Bootstrap'] and
            f'{len(SOURCE.read_bytes().splitlines()):,}' in files['Bootstrap'], 'source size')
    costs = ('steps', 'allocated', 'peak', 'heap', 'stack', 'collections', 'size')
    counts = ('claims', 'fresh', 'reused', 'released', 'live')
    for key, row in counters.items():
        for columns in (costs, counts):
            body = ' | '.join(format(row[k], ',') for k in columns)
            require(body in files['Costs'], 'stale resource row', key, columns)
    counts = data('runtime/heap/witness.json')['reclaimed']['Pair']['trace']
    for event in counts:
        expected = '| {step} | {pc} | `{word}` |'.format(**event)
        require(expected in files['Runtime'], 'stale instruction', expected)
    delay = data('runtime/sharing/witness.json')['one_delay']
    require(all(str(item['step']) in files['Runtime'] for item in delay[:7])
            and str(delay[0]['slot']) in files['Runtime'], 'stale sharing witness')
    return dict(hashes=hashes, generations=sorted(counters), instructions=len(counts),
                shared_generation=delay[0]['generation'])


def review(folder, destination):
    modules = folder / 'modules'
    docs = {key: ROOT / f'docs/{key}.md' for key in DOCUMENTS}
    files = {key: src.read_text() for key, src in docs.items()}
    release = SOURCE.read_text('ascii').splitlines()
    with (modules / 'locations.tsv').open() as stream:
        locations = {r['name']: r for r in csv.DictReader(stream, delimiter='\t')}
    graph = json.loads((modules / 'dependencies.json').read_bytes())
    require(set(locations) == set(graph['owners']), 'stale symbol index')
    for path, module in graph['files'].items():
        require(digest(ROOT / 'src' / path) == module['sha256'], 'source changed', path)
    checked = {}
    for doc, body in files.items():
        for name, path, line in SOURCE_LINK.findall(body):
            row = locations[name]
            require((path, line) == (row['module'], row['line']), 'wrong source link', doc, name)
            local = (ROOT / 'src' / path).read_text('ascii').splitlines()[int(line) - 1]
            published = release[int(row['release']) - 1]
            require(name in local and name in published and
                    (row['kind'] == 'identity' or local == published), 'wrong release link', name)
            checked.setdefault(name, []).append(doc)
    require(REQUIRED <= set(checked), 'missing route', sorted(REQUIRED - set(checked)))
    terms = ('Name', 'Tree', 'Site', 'Form', 'Cell', '物理位置', '绑定', '版本', '观察',
             'Work', 'Here', 'More', 'Ready', 'Finish')
    require(all(term in files['Architecture'] for term in terms), 'missing term')
    for item in HISTORICAL | set(GATES):
        require(files['Verification'].count('| `' + item + '` |') == 1,
                'need one matrix row', item)
    record(destination, dict(passed=True, documents={k: digest(v) for k, v in docs.items()},
           linked_names=checked, terms=terms, frozen=sorted(HISTORICAL), gates=list(GATES),
           measured=measured_references(folder, files),
           scope='Source locations, release hashes, resource rows, traces, vocabulary and mappings.'))
    print('PASS', len(checked), 'named source links, all modules and review tables')


if __name__ == '__main__':
    review(Path(sys.argv[1]), Path(sys.argv[2]))

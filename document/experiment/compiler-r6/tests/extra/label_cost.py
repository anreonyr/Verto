"""Compare the same R2 table operations under the ordinary and counting guests."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from common import digest, record, require
from meter import observe
from scope_cost import COUNTERS
from tables import workload


def compare(old, new, out):
    out.mkdir(parents=True)
    results = {}
    signatures = []
    for label, folder in [('before', old), ('after', new)]:
        data = json.loads((folder/'result.json').read_bytes())
        image = folder/'Table.elf'
        require(digest(image) == data['build']['elf'], 'changed table program', label)
        # The path endpoint is the selected octet, not an intermediate heap slot.
        cases = {r['name']: [r['guest']['status'], r['result'], r.get('path', [None])[-1]]
                 for r in data['cases']}
        signatures.append(cases)
        measurements = results[label] = dict(module=data['module'], compiler=data['build']['compiler'],
                                             program=data['build']['source'])
        for spread, group in [(False, 'same'), (True, 'spread')]:
            samples = measurements[group] = {}
            for n, plain in data[group].items():
                stream, expected = workload(int(n), spread)
                _, stats = observe(image, stream, out/label/group/n, expected=expected)
                require(stats['guest'] == plain, 'ordinary counts changed', label, group, n)
                samples[n] = {key: stats[key] for key in COUNTERS}
    require(signatures[0] == signatures[1], 'observable case changed')
    for group in ('same', 'spread'):
        for n, sample in results['before'][group].items():
            other = results['after'][group][n]
            for key in ('input_sha256', 'output_sha256'):
                require(sample[key] == other[key], group, n, key)
    record(out/'summary.json', dict(cases=signatures[0], **results))
    print('PASS', len(signatures[0]), 'case outcomes, both programs and all table workloads')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old', type=Path, help='tables.py results for the previous Name.vt')
    parser.add_argument('new', type=Path, help='tables.py results for the current Name.vt')
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    compare(args.old, args.new, args.out)

"""Summarize an Allocation.py JSON file as tab-separated totals and per-kind or per-rule rows."""
import argparse, collections, csv, json, sys
from pathlib import Path


def aggregate(sites, group):
    groups=collections.defaultdict(collections.Counter)
    for site in sites:
        key=site[group] if group else 'total'
        groups[key].update({k:v for k,v in site.items() if k not in ('pc','kind','rule')})
    for name,m in sorted(groups.items(),key=lambda a:-a[1]['slots']):
        counts={'firstLag':m['slots']-m['read0'], 'lastLag':m['slots']-m['read0'],
                'readSpan':m['slots']-m['read0'], 'afterLast':m['slots']-m['read0'],
                'age':m['slots'], 'ageFreed':m['freed'], 'ageAtExit':m['liveAtExit']}
        means={k+'Mean':round(m[k]/n,2) if n else '' for k,n in counts.items()}
        yield dict(group=group or 'total',name=name,bytes=m['slots']*32,peakBytes=m['atPeak']*32,**m,**means)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('data',type=Path)
    args=ap.parse_args()
    data=json.loads(args.data.read_text())
    sites=data['sites']
    dimensions=[None,'kind']
    if sites and 'rule' in sites[0]:
        dimensions.append('rule')
    if sum(s['slots'] for s in sites)*32!=data['allocated'] or sum(s['atPeak'] for s in sites)*32!=data['peak']:
        raise ValueError('unbalanced totals')
    out=None
    for group in dimensions:
        for row in aggregate(sites,group):
            if out is None:
                out=csv.DictWriter(sys.stdout,fieldnames=list(row),delimiter='\t',lineterminator='\n')
                out.writeheader()
            out.writerow(row)


if __name__=='__main__':main()

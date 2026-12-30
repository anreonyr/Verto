"""Build an offline RV64I observer for the supplied Verto kernel.
Usage: python3 check/Allocation.py [project-directory] [--input source.vt]
       [--map symbols.tsv] [--trace raw.tsv] [--expect expected.elf]
Aggregate counts per allocation site go to stdout as JSON.
"""
import argparse, bisect, csv, hashlib, json, re, subprocess, sys, tempfile
from pathlib import Path


def positions(src, image):
    base = int.from_bytes(image[80:88], 'little')
    start = int.from_bytes(image[24:32], 'little') - base
    pos = start
    words = re.compile(r'\b(?:Addi|Slli|Srli|Add|Lui|Beq|Bne|Bltu|Jal|Jalr|Ld|Lwu|Sd)\s*\(')
    labels, rows, group = {}, {}, {}
    kernel = src.split('Kernel ~ => (', 1)[1].split('// 6d   Image', 1)[0]
    for line in kernel.splitlines():
        row = line.split('//', 1)[0].strip()
        if row in ('', ')'):
            continue
        label = re.fullmatch(r'Label\s*\((.+)\)', row)
        if label:
            key = label.group(1).replace(' ', '')
            if key in labels:
                raise ValueError('duplicate label ' + key)
            labels[key] = pos
            continue
        n = {'PackRefs': 2, 'SplitRefs': 4, 'Ecall': 1}.get(row.split()[0],len(words.findall(row)))
        if n == 0:
            raise ValueError('unsupported instruction ' + row)
        rows[pos+4*(n-1)] = row
        for k in range(n):group[pos+4*k]=key
        pos += 4*n
    def site(key,opcode=None):
        offset = labels[key]
        if opcode is not None and image[offset] & 127 != opcode:
            raise ValueError('instruction mismatch at ' + key)
        return offset
    def unique(key,pattern):
        a = [off for off,s in rows.items() if group[off]==key and re.fullmatch(pattern,s)]
        if len(a)!=1:raise ValueError('ambiguous site '+key+' '+str(a))
        return a[0]
    def reg(off,shift):
        return int.from_bytes(image[off:off+4], 'little') >> shift & 31
    cc = [k for k,s in rows.items() if s == 'Jal (Caller, Label(ClaimSlot))']
    if len(cc)!=4 or len({reg(k,7) for k in cc})!=1: raise ValueError('unrecognized claim origins')
    sites = dict(
        END=pos, PRINT=site('Print,Write',3), INPUT=unique('Read,Atom',r'Sd \(PairTag, Heap, 0\)'),
        RELEASE_NEW=unique('Release',r'Sd \(Free, Limit, 0\)'),
        RELEASE_FREE=site('Release,Free',35), SCAN=site('Scan',35), TAKE=unique('ClaimSlot,Free',r'Ld \(Free, Free, 0\)'),
        CLAIM=site('ClaimSlot,New',35), CALLER=reg(cc[0],7),
        RESERVE=site('Reserve',111), MAKE=site('MakePair',111), BACK=site('MakePair,Back',111),
        DELAY=site('Suspend,New',111), OPEN=site('DelayTag,Open',3),
        POP=unique('Complete,Pop',r'Ld \(Result, Second, 16\)'),
        PUBLISH=unique('Publish,Tail',r'Sd \(PairTag, Second, 0\)'),
        SHARE=unique('Shared,Ready',r'Sd \(First, Second, 0\)'))
    kinds = {
        'CompareTree,Begin','CompareTree,Head','CompareTree,Tail','CompareForm,More',
        'CompareForm,Atom','Left','Left,Fork','Left,More','Left,Atom','Right',
        'Right,Fork','Right,More','Right,Atom','TestWord',
        'Complete,Mark','Complete,More','Complete,PairTag,More','Complete,Right','Complete,Pop',
        'Output,More','Output,Head','Output,Leaf','Output,Atom','Print,More','Print,Write'}
    selected = []
    for off,k in group.items():
        if image[off]&127!=3:continue
        imm=reg(off,20)
        if k=='Shared,Ready':
            selected.append((off,2))
            continue
        if k not in kinds:continue
        if k in ('Left,More','Complete,Pop') and imm==8:continue
        if k=='Right,Fork' and imm==16:continue
        selected.append((off,1))
    return ''.join(f'#define SITE_{k} {v}u\n' for k,v in sites.items())+(
        'static const unsigned char loads[SITE_END/4]={\n'+
        ''.join(f'    [{i//4}]={mode},\n' for i,mode in selected)+'};\n')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    check=Path(__file__).resolve().parent
    ap.add_argument('project',nargs='?',type=Path,default=check.parent)
    ap.add_argument('--input',type=Path)
    ap.add_argument('--map',type=Path)
    ap.add_argument('--trace',type=Path)
    ap.add_argument('--expect',type=Path)
    args=ap.parse_args()
    src=(args.project/'Verto.vt').read_bytes()
    path=args.project/'Verto.elf'
    image=path.read_bytes()
    stream=args.input.read_bytes() if args.input else src
    with tempfile.TemporaryDirectory(prefix='verto-life-') as directory:
        tmp=Path(directory)
        (tmp/'Sites.h').write_text(positions(src.decode(),image),encoding='ascii')
        probe=tmp/'observe'
        subprocess.run(['cc','-std=gnu11','-O3','-Wall','-Wextra','-I',str(tmp),
                       str(check/'Allocation.c'),'-o',str(probe)],check=True)
        run=subprocess.run([str(probe),str(path)]+([str(args.trace)] if args.trace else []),
                           input=stream,capture_output=True)
        if run.returncode:
            sys.stderr.buffer.write(run.stderr[:2048])
            raise SystemExit('observer failed')
        stats=json.loads(run.stderr)
    if args.expect:
        assert run.stdout==args.expect.read_bytes(),'wrong output image'
    if not args.input:assert run.stdout==image,'non-reproducing bootstrap'
    digest=lambda b:hashlib.sha256(b).hexdigest()
    stats.update(source=digest(stream),compiler=digest(image),image=digest(run.stdout))
    if args.map:
        with args.map.open() as f:syms=sorted((int(r['pc']),r['rule']) for r in csv.DictReader(f,delimiter='\t'))
        names=[k for k,_ in syms]
        def symbol(pc):
            if not pc:return '(input)'
            j=bisect.bisect_right(names,pc)-1
            if j<0:raise ValueError('PC outside map')
            return syms[j][1]
        for r in stats['sites']:r['rule']=symbol(r['pc'])
    print(json.dumps(stats,ensure_ascii=False,separators=(',',':')))

if __name__=='__main__':main()

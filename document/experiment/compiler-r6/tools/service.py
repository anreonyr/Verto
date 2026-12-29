"""Check requests, replies and committed prefixes against a separate stream model."""
from common import digest,record,require
from meter import load_csv,hits

START=0x02000000
WIDTH=8


def model(data,scripts,*,special=False):
    limits={key:iter(scripts.get(key,[])) for key in ('reads','writes')}
    used={key:0 for key in limits}
    transactions=[]

    def reply(kind,offset,offered,available):
        key=kind.lower()+'s'
        while True:
            grant=next(limits[key],None)
            if grant is not None:used[key]+=1
            else:grant=1
            actual=0 if grant==-2 else min(grant,offered,available)
            transactions.append([kind,START+offset*8,offered,actual])
            if actual!=-4:return actual

    def finish(code,committed):
        return dict(requests=transactions,consumed=read,used=used,status=code,output=committed.hex())
    read=0
    while True:
        received=reply('Read',0,WIDTH,len(data)-read)
        if received<0:return finish(1,b'')
        if received==0:break
        read+=received
    if special and data[:read].startswith(b'F'):return finish(1,b'')
    result=b'P' if special else data[:read]
    sent=0
    while sent<len(result):
        offset=sent%WIDTH
        offer=min(WIDTH-offset,len(result)-sent)
        completed=reply('Write',offset,offer,offer)
        if completed<=0:return finish(1,result[:sent])
        sent+=completed
    return finish(0,result)


def actual(folder):
    rows=load_csv(folder/'service.csv')
    require(len(rows)%2==0,'request without reply')
    result=[]
    prior=0
    for q,r in zip(rows[::2],rows[1::2]):
        kind=q['event'].removesuffix('Bytes')
        require(kind in ('Read','Write') and r['event']==kind+'Reply'
                and q['step']>prior and r['step']>q['step']
                and r['cursor']==q['cursor'] and r['offered']==q['offered'],
                'wrong service order',q,r)
        result.append([kind,r['cursor'],r['offered'],r['result']])
        prior=r['step']
    return result


def check(suite):
    tests=[
        ('empty',b'',{},False),('binary',bytes(range(256)),{},False),
        ('retry',b'A\0BC\xffDEFGHIJK',dict(reads=[-4,-4,1,-4],writes=[-4,1,-4]),False),
        ('eof',b'WXYZ',dict(reads=[1,1,-2]),False),
        ('read-error',b'INPUT',dict(reads=[1,1,-1]),False),
        ('write-error',b'OUTPUT',dict(writes=[1,-4,1,-1]),False),
        ('zero-write',b'OUTPUT',dict(writes=[1,-2]),False),
        ('late-failure',b'Foo',{},True),('other-branch',b'Bar',{},True),
        ('short',bytes(range(23)),dict(reads=[-4,2,7,3,19,6],writes=[3,-4,2,9,4,5,1,3]),False),
        ('partial-error',b'abcdefghijkl',dict(reads=[6,8],writes=[4,2,-1]),False),
        ('early-eof',b'0123456789',dict(reads=[4,2,-2],writes=[2,5]),False)
    ]
    report={}
    for key,inp,scripts,special in tests:
        expected=model(inp,scripts,special=special)
        path='LateFailure' if special else 'Echo'
        common=all(n<=1 for limits in scripts.values() for n in limits)
        case=dict(input_hex=inp.hex(),scripts=scripts,expected=expected,targets={})
        for target in (['default','buffer'] if common else ['buffer']):
            folder=suite.out/'service'/key/target
            elf=suite.program(path,target)
            output,m=suite.check(elf,inp,folder,bytes.fromhex(expected['output']),
                                status=expected['status'],buffer=target=='buffer',
                                service=True,trace=500,scripts=scripts)
            rows=actual(folder)
            require(expected['requests']==rows and expected['consumed']==m['input_nodes']
                    and hits(m,'ServiceFailure')==expected['status'] and hits(m,'Done')==1-expected['status']
                    and m['exit_calls']==1,'service contract',key,target,rows[:3])
            if target=='buffer':
                c=m['cursors']
                require((c['read'],c['written'],c['read_script'],c['write_script'])==
                        (expected['consumed'],len(output),expected['used']['reads'],expected['used']['writes']),
                        'uncommitted buffered data',key,c)
                require(m['read_calls']==m['write_calls']==0,'memory service issued I/O')
            else:
                require(m['read_calls']==sum(t[0]=='Read' for t in rows)
                        and m['write_calls']==sum(t[0]=='Write' for t in rows),'duplicate syscall')
            if key=='late-failure':
                require(not any(t[0]=='Write' for t in rows) and hits(m,'OpenDelay')>m['published'],
                        'unvalidated output or selection retried')
            case['targets'][target]=dict(elf=digest(elf),requests=rows,status=m['status'],
                        output=output.hex(),read_calls=m['read_calls'],write_calls=m['write_calls'],
                        cursors=m.get('cursors'),steps=m['steps'])
        if common:
            a,b=case['targets'].values()
            require(a['elf']!=b['elf'] and all(a[k]==b[k] for k in ('requests','status','output')),
                    'different logical result',key)
        report[key]=case
    record(suite.out/'service/results.json',report)
    print('PASS R5/T3',len(tests),'cases,',sum(len(x['targets']) for x in report.values()),
          'stream executions per observer',flush=True)
    return report

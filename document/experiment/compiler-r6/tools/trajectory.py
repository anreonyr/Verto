"""Read instruction words, effective addresses and live registers from executions."""
from collections import Counter
from itertools import pairwise
import gzip
import struct
from common import require,record
from meter import BASE,directory,instructions,load_csv

STACK_POINTER=(1<<33)-4096


def word(image,pc):
    return struct.unpack_from('<I',image,pc-BASE)[0]


def signed(value,width):
    return value-(1<<width) if value>>(width-1) else value


def counts(path):
    with gzip.open(path/'pc.bin.gz','rb') as f:
        return [n for n, in struct.iter_unpack('<Q',f.read())]


def accesses(image,frames):
    for (i,pc,r),(j,_,after) in pairwise(frames):
        require(i+1==j and r[2]==after[2]==STACK_POINTER,'lost protected register or trace',i)
        w=word(image,pc)
        op,d,a,b,mode=w&127,w>>7&31,w>>15&31,w>>20&31,w>>12&7
        if op not in (3,35):
            continue
        load=op==3
        require(mode==3 or (load and mode==6),'unsupported transfer',hex(w))
        offset=signed(w>>20 if load else (w>>25)*32+d,12)
        addr=(r[a]+offset)%2**64
        yield dict(step=i,pc=pc,word=f'{w:08x}',access='load' if load else 'store',
                   width=8 if mode==3 else 4,base_register=a,base=r[a],offset=offset,address=addr,
                   data_register=d if load else b,value=after[d] if load else r[b])


def fields(image,folder):
    data=directory(image)
    events=load_csv(folder/'events.csv')
    event=next(t for t in events if t['event']=='published' and t['kind']==data['tags']['Pair'])
    start=event['slot']
    expected=[event['head'],event['tail'],data['tags']['Pair']]
    require(event['head']==0x03000000+ord('B')*256 and event['tail']!=event['head'],'symmetric control')
    ops=[a for a in accesses(image,list(instructions(folder))) if start<=a['address']<start+32]
    stores=[a for a in ops if a['access']=='store' and a['step']<=event['step']][-3:]
    require([a['address']-start for a in stores]==[data['head'],data['tail'],0]
            and [a['value'] for a in stores]==expected,'wrong physical publication',stores)
    loads=[]
    for store in stores[:2]:
        read=next(a for a in ops if a['step']>event['step'] and a['access']=='load'
                  and a['address']==store['address'])
        require(read['value']==store['value'],'reader returned another value')
        loads.append(read)
    result=dict(publication=event,writes=stores,reads=loads)
    record(folder/'addresses.json',result)
    return result


def transfer(image,folder,*,mutated=False):
    """Witness one reuse, including the successor load, all payload stores and tag."""
    info=directory(image)
    roles=info['registers']
    free,slot=roles['FirstFree'],roles['ClaimedSlot']
    require((free,slot)==((26,23) if mutated else (23,26)),'register mapping')
    trace=list(instructions(folder))
    visits=[i for i,(_,pc,_) in enumerate(trace) if pc==info['pc']['FromFree']]
    require(len(visits)>=2,'no multi-element reuse')
    witness={}
    for i in visits[:-1]:
        seq,pc,before=trace[i]
        _,load_pc,during=trace[i+1]
        _,next_pc,after=trace[i+2]
        w=word(image,pc)
        require(load_pc==pc+4 and next_pc==pc+8 and (w&127)==(51 if mutated else 19)
                and w>>7&31==slot and w>>15&31==free and (w>>12&7)==0 and w>>20==0,
                'unexpected old-head transfer',hex(w))
        old=before[free]
        following=after[free]
        require(old==during[free]==during[slot]==after[slot] and following!=old,'lost list head')
        if not following:continue
        chunk=trace[i:i+14]
        mem=list(accesses(image,chunk))
        touch=[a for a in mem if old<=a['address']<old+32]
        require(touch and touch[0]['pc']==load_pc and touch[0]['access']=='load'
                and touch[0]['base_register']==touch[0]['data_register']==free
                and touch[0]['address']==old and touch[0]['value']==following,'bad successor')
        stores=[a for a in touch if a['access']=='store'][:4]
        require(len(stores)==4 and [a['address']-old for a in stores]==
                [info['trace'],info['head'],info['tail'],0] and stores[0]['value']==0,
                'field order',touch)
        require(len([a for a in touch if a['step']<stores[-1]['step'] and a['access']=='load'])==1,
                'read in-progress node')
        tag=stores[-1]['value']
        kind=next(k for k,v in info['tags'].items() if v==tag)
        if kind in witness:continue
        selected=[(t,p,regs) for t,p,regs in chunk if t<=stores[-1]['step']]
        require(all(r[roles['AfterClaim']]==before[roles['AfterClaim']] for _,_,r in selected),
                'lost return address')
        witness[kind]=dict(old_head=old,new_head=following,claimed=old,step=seq,
            instruction='add' if mutated else 'addi',copy_word=f'{w:08x}',free=free,slot=slot,
            trace=[dict(step=t,pc=p,word=f'{word(image,p):08x}',first_free=r[free],claimed_slot=r[slot],
                        after_claim=r[roles['AfterClaim']],stack_pointer=r[2]) for t,p,r in selected],
            memory=[a for a in mem if a['step']<=selected[-1][0]],fields=stores)
        if len(witness)==2:break
    require(set(witness)=={'Pair','Delay'},'missing kind',list(witness))
    # A memory-to-memory delay field uses a spare register, not either list register.
    scratch=witness['Delay']['fields'][2]['data_register']
    require(scratch==(31 if mutated else 30),'wrong operand pool',scratch)
    record(folder/'reuse.json',witness)
    return witness


def loop(image,folders,expected):
    """Recover an actual unconditional backwards JAL with one visit per iteration."""
    meta=directory(image)
    traces=[counts(f) for f in folders]
    candidates=[]
    for pc in range(meta['main'],BASE+len(image),4):
        w=word(image,pc)
        if w&4095!=111:continue
        delta=signed((w>>31)<<20 | w&0xff000 | (w>>9)&2048 | (w>>20)&2046,21)
        if delta>=0 or pc+delta<meta['main']:continue
        before=[t[(pc-BASE)//4] for t in traces]
        after=[t[(pc+delta-BASE)//4] for t in traces]
        if before==expected and after==[x+1 for x in expected]:
            candidates.append(dict(pc=pc,target=pc+delta,word=f'{w:08x}',visits=before,entries=after))
    require(candidates,'no live loop back edge')
    return candidates

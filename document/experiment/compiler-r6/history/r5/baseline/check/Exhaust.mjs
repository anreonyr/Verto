import assert from 'node:assert/strict'
import {source,prior,current,build,run} from './Offline.mjs'
import {layout} from './Locations.mjs'
import {frequentScans} from './Interval.mjs'

// x and y retain the first name. Every subsequent pair u,v is equal
// but differs from x. Reissuing the first name to u would falsely
// succeed in Different. The final comparison needs the original x,y.
const program=`
Main (m : xs) => Begin ((66 : 84),(66 : 84),m,xs)
Begin (x,y,m,xs) => First (((x : 73),(y : 73)),(x,y,m,xs),~)
First
    row :: @(x,x) => Start row
    _ => Fault (~,(90))
Start (_,(x,y,m,xs),out) => Round (xs,(x,y),m,out)
Round
    ((d : xs),a,m,out) => Samples ((Gate d : 84),(Gate d : 84),xs,a,m,out)
    (~,(x,y),m,out) => Finish (((x : Last (m,76)),(y : Last (m,82))),out,~)
Samples (u,v,xs,a,m,out) => Equal (((u : 73),(v : 73)),(u,xs,a,m),out)
Equal
    row :: @(x,x) => Probe row
    _ => Fault (~,(89))
Probe (_,(u,xs,a :: (x,_),m),out) => Different (((x : 73),(u : 73)),(xs,a,m),out)
Different
    @(x,x) => Fault (~,(88))
    (_,args,out) => Again (args,(78 : out))
Again ((xs,a,m),out) => Round (xs,a,m,out)
Finish
    row :: @(x,x) => Done row
    _ => Fault (~,(87))
Done (_,out,_) => out
Gate
    65 => Fault (~,(83))
    d => d
Last
    (1,n) => Fault (~,(n))
    (2,82) => Fault (~,(82))
    _ => 73
Fault (0,_) => 90
`
const a=build(prior,program,'v14'),b=build(current,program,'v15')
const {labels,rows}=layout(source)
const base=b.readUInt32LE(80)
const reg={}
rows.forEach(([f,x,y],i)=>{
    if(f!=='Addi'&&f!=='Ld')return
    const bits=b.readUInt32LE(416+4*i)
    reg[x]=bits>>>7&31
    reg[y]=bits>>>15&31
})
// Change only the upper-bound test in a private copy of the small guest.
const count=rows.findIndex(([f,d,x,k])=>f==='Ld'&&d==='Address'&&x==='Empty'&&k==='56')
assert.ok(count>=0)
const limit=416+4*(count+2)
const [op,,argument,amount]=rows[count+2]
assert.equal(op,'Srli')
assert.equal(argument,'Address')
assert.equal(+amount,22)
assert.deepEqual(rows[count+4],['Sd','Address','Empty','56'])
const stop=base+labels.get('CompareTree,Back,Check')
const fork=base+labels.get('CompareTree,Fork')
const same=base+labels.get('CompareTree,Same')
const tag=base+labels.get('PairTag')
function lower(elf,width){
    const copy=Buffer.from(elf)
    const ins=elf.readUInt32LE(limit)
    assert.equal(ins&0x707f,0x5013)
    assert.equal(ins>>>20,+amount)
    copy.writeUInt32LE((ins&0xfffff)|(width<<20),limit)
    return copy
}
function watch(max){
    let last=0,attempt=0,refused=0,firstX,firstY,lookup=0,hit=0
    function observe(n,pc,lo,hi,reads,out,pages,returned){
        if(pc!==base+limit&&pc!==stop&&pc!==fork&&pc!==same)return
        const val=k=>lo[reg[k]]+hi[reg[k]]*4294967296
        const read=p=>pages[Math.floor(p/1048576)][(p&1048575)>>>2]
        const counter=()=>read(val('Empty')+56)+4294967296*read(val('Empty')+60)
        const x=val('First'),y=val('Second')
        if(pc===base+limit){
            assert.equal(attempt,0)
            assert.equal(counter(),last)
            attempt=val('Address')
            assert.equal(attempt,last+1)
        }
        if(pc===stop&&attempt){
            if(attempt>max)refused++
            else last=attempt
            assert.equal(counter(),last)
            for(const p of [x,y]){
                assert.equal(read(p),tag)
                assert.equal(read(p+4),attempt>max?0:attempt*2)
            }
            if(attempt===1&&!firstX){firstX=x;firstY=y}
            attempt=0
        }
        if(x===firstX&&y===firstY){
            if(pc===fork)lookup=n
            if(pc===same&&lookup){
                assert.ok(!returned.has(x)&&!returned.has(y))
                assert.equal(read(x+4),2)
                assert.equal(read(y+4),2)
                assert.equal(counter(),max)
                hit=n
            }
        }
    }
    function finish(marker){
        assert.ok(refused>0)
        assert.equal(attempt,0)
        assert.equal(last,max)
        if(marker!==83)assert.ok(hit>lookup&&lookup>0)
        return {max,refused,lookup,hit}
    }
    return {observe,finish}
}
const totals={cases:0,faults:0,refused:0,reused:0,scans:0,demands:0}
for(const [mode,old,now] of [['normal',a,b],['4K',frequentScans(a),frequentScans(b)]]){
    for(const n of [63,1024])for(const m of [0,1,2,3]){
        const input=[m,...Array.from({length:n},(_,i)=>67+(i%29))]
        if(m===3)input[n]=65
        const marker=[-1,76,82,83][m],before=[],normal=[]
        const ref=run(old,input,20_000_000,undefined,undefined,before)
        const unrestricted=run(now,input,20_000_000,undefined,undefined,normal)
        assert.equal(ref.marker,marker)
        assert.equal(ref.status,+!!m)
        assert.equal(ref.output.toString(),m?'':'N'.repeat(n))
        assert.deepEqual(normal,before)
        for(const width of [1,2,4]){
            const test=watch(2**width-1),after=[]
            const r=run(lower(now,width),input,20_000_000,undefined,undefined,after,test.observe)
            assert.deepEqual(after,before)
            for(const k of ['status','marker','output','allocated','heapPeak','collections','reusedSlots']){
                assert.deepEqual(unrestricted[k],ref[k],k)
                assert.deepEqual(r[k],ref[k],k)
            }
            const data=test.finish(marker)
            if(n===1024&&!m)console.log(mode,width,data,r.steps,r.collections,r.reusedSlots)
            totals.cases++;totals.faults+=r.status;totals.refused+=data.refused
            totals.reused+=r.reusedSlots;totals.scans+=r.collections;totals.demands+=after.length
        }
    }
}
assert.ok(totals.reused&&totals.scans>totals.cases)
console.log('PASS',totals)

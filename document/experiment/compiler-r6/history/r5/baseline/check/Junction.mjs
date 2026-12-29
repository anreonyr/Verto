import {checkPair,childAt} from './Pairs.mjs'
import {extensionSite,observationOrder} from './Prior.mjs'
import {index} from './Locations.mjs'
import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

import {cases,spec,leaves} from './Cases.mjs'
const order=observationOrder()
for(const [version,c] of [['v14',prior],['v15',current]]){
    let count=0,faults=0,scans=0,reused=0,pairs=0
    for(const [kind,src] of cases){
        const {path}=spec
        const g=build(c,src,version+'/'+kind)
        const counter=version==='v14'?extensionSite(g):index('Shared,New')
        for(const [mode,m] of [['normal',g],['4K',frequentScans(g)]]) {
            for(const n of [0,1,2,31,64,128,257]){
                const xs=Array.from({length:n},(_,j)=>(j*197+33)&255)
                const p=leaves(path,xs)
                for(const i of [66,67])for(const gate of [0,1,2]){
                    const id=[version,kind,mode,n,i,gate].join('/')
                    const equal=i===66
                    // An earlier mismatch suppresses every gate. If both sides
                    // agree the first left fault wins, inner before outer.
                    const marker=equal&&gate?(gate===1?77:76):-1
                    const want=marker<0?[equal?89:78,...p,...p]:[]
                    const boot=m.readUInt32LE(24)-m.readUInt32LE(m.readUInt32LE(32)+16)
                    const empty=m.readUInt32LE(boot-160),tag=m.readUInt32LE(boot-136)
                    const observed=[]
                    const visits=new Uint32Array(m.length/4)
                    const r=run(m,[gate,i,...xs],100_000_000,({status,peek,heapBase,frontier,returned})=>{
                        if(status)return
                        assert.equal(peek(empty+16),empty,id)
                        assert.equal(peek(empty+20),0,id)
                        for(let p=heapBase;p<frontier;p+=32) {
                            if(returned.has(p)||peek(p)!==tag)continue
                            checkPair(peek,p,tag,heapBase,frontier,returned,id,version)
                            for(const off of [8,16]){
                                const child=childAt(peek,p,off,version)
                                assert.ok(child>=empty&&child<frontier&&child%8===0,id)
                                assert.ok(!returned.has(child),id)
                            }
                            pairs++
                        }
                    },visits,observed)
                    order.sample(id,observed)
                    assert.equal(visits[counter],0,id)
                    if(kind==='local')assert.ok(visits[index('Shared,Store')]>0,id)
                    assert.equal(r.status,+(marker>=0),id)
                    assert.equal(r.marker,marker,id)
                    assert.deepEqual(r.output,Buffer.from(want),id)
                    count++; faults+=+(marker>=0); scans+=r.collections; reused+=r.reusedSlots
                    if(gate===0&&equal&&n>=128)
                        console.log(version,kind,mode,n,r.steps,r.allocated,r.heapPeak,r.stack,g.length,r.collections,visits[counter])
                }
            }
        }
    }
    assert.ok(scans>count&&reused>0)
    assert.ok(pairs>1000)
    console.log('PASS',version,{count,faults,scans,reused,pairs})
}
order.verify()

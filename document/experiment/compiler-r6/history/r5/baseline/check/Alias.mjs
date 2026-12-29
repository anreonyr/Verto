import {checkPair} from './Pairs.mjs'
import {extensionSite,observationOrder} from './Prior.mjs'
import {index} from './Locations.mjs'
import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

import {program} from './Offset.mjs'
const order=observationOrder()
for(const [version,c] of [['v14',prior],['v15',current]]){
    let count=0,failures=0,scans=0,reuse=0,extensions=0,pairs=0
    for(const k of [1,2,3,8]){
        const g=build(c,program(k),version+' shifted '+k)
        const counter=version==='v14'?extensionSite(g):index('Shared,New')
        for(const [mode,elf] of [['normal',g],['4K',frequentScans(g)]]) {
            const boot=elf.readUInt32LE(24)-elf.readUInt32LE(elf.readUInt32LE(32)+16)
            const tag=elf.readUInt32LE(boot-136)
            for(const n of [0,1,2,7,8,9,31,128,257,512])for(let which=0;which<8;which++){
                const id=[version,k,mode,n,which].join('/')
                const observed=[]
                const visits=new Uint32Array(elf.length/4)
                const r=run(elf,[which,...Array(n).fill(65)],100_000_000,({status,peek,heapBase,frontier,returned})=>{
                    if(status)return
                    for(let a=heapBase;a<frontier;a+=32) {
                        if(returned.has(a)||peek(a)!==tag)continue
                        checkPair(peek,a,tag,heapBase,frontier,returned,id,version)
                        pairs++
                    }
                },visits,observed)
                order.sample(id,observed)
                const fail=which>=4
                assert.equal(r.status,+fail,id)
                assert.equal(r.marker,fail?76:-1,id)
                assert.equal(r.output.toString(),fail?'':'N',id)
                const hits=visits[counter]
                assert.equal(hits,0,id)
                if(n===512&&which<4)console.log(version,k,mode,which,n,r.steps,r.allocated,r.heapPeak,r.stack,g.length,r.collections,hits)
                count++;failures+=+fail;scans+=r.collections;reuse+=r.reusedSlots;extensions+=hits
            }
        }
    }
    assert.ok(scans>count&&reuse>0)
    console.log('PASS',version,{count,failures,scans,reuse,extensions,pairs})
}
order.verify()

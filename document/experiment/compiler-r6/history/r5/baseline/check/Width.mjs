import assert from 'node:assert/strict'
import {prior,current,build,run,source} from './Offline.mjs'
import {lifetime} from './Examples.mjs'
import {frequentScans} from './Interval.mjs'
import {layout} from './Locations.mjs'
const {labels}=layout(source)
const base=2**32
const seed=build(prior,lifetime,'v14'),now=build(current,lifetime,'v15')
let crossings=0, named=0
let cases=0,scans=0
for(const input of [[2,0,...Array(1024).fill(66)],
                    [1,0,66,66,...Array(257).fill(65),0,...Array(128).fill(65)]]){
    for(const [mode,old,g] of [['normal',seed,now],['4K',frequentScans(seed),frequentScans(now)]]){
        const before=[]
        const ref=run(old,input,50000000,undefined,undefined,before)
        assert.equal(ref.status,0)
        const path=g.readUInt32LE(80)+labels.get('CompareTree,Fork')
        const reg=g.readUInt32LE(labels.get('CompareTree,Fork'))>>>15&31
        const normal=run(g,input,50000000)
        for(const room of [32,4096,16384,32768]){
            const x=Buffer.from(g)
            assert.equal(x.readBigUInt64LE(184),268435456n)
            x.writeUInt32LE(base-room,184)
            const trace=[]
            const r=run(x,input,50000000,undefined,undefined,trace,(n,pc,lo,hi,ix,out,pages)=>{
                if(pc!==path)return
                const read=p=>pages[Math.floor(p/1048576)]?.[(p&1048575)>>>2]??0
                const p=lo[reg]+hi[reg]*base
                if(p>=base){
                    crossings++
                    const name=read(p+4)
                    if(name>0&&name<2**23)named++
                }
            })
            for(const key of ['output','status','marker','heapPeak','allocated','reusedSlots','collections'])
                assert.deepEqual(r[key],ref[key],key)
            assert.deepEqual(trace,before)
            assert.equal(r.stack,normal.stack)
            assert.ok(r.heap>room)
            scans+=r.collections;cases++
            console.log(mode,input[0],room,r.steps,r.collections,r.reusedSlots,r.heap)
        }
    }
}
assert.ok(crossings&&named)
console.log('PASS',{cases,scans,crossings,named})

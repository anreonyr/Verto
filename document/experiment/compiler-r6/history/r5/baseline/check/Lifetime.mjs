import assert from 'node:assert/strict'
import {prior,current,run,build} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

import {lifetime as source} from './Examples.mjs'
const old=build(prior,source,'v14')
const now=build(current,source,'v15')
const stats={cases:0,faults:0,demands:0,scans:0,reused:0}
for(const [mode,a,b] of [['normal',old,now],['4K',frequentScans(old),frequentScans(now)]]){
    function check(id,input,want,marker,show=false){
        const before=[],after=[]
        const v=run(a,input,100_000_000,undefined,undefined,before)
        const w=run(b,input,100_000_000,undefined,undefined,after)
        for(const r of [v,w]){
            assert.equal(r.marker,marker,id)
            assert.equal(r.status,+(marker>=0),id)
            assert.equal(r.output.toString(),marker>=0?'':want,id)
        }
        assert.ok(before.length>0,id)
        assert.deepEqual(after,before,id)
        stats.cases++;stats.faults+=w.status;stats.demands+=before.length
        stats.scans+=w.collections;stats.reused+=w.reusedSlots
        if(show)console.log(id,v.steps,w.steps,v.allocated,w.allocated,v.heapPeak,w.heapPeak,v.stack,w.stack,a.length,b.length,v.collections,w.collections,v.reusedSlots,w.reusedSlots,before.length)
        return w
    }
    for(const n of [0,8,128])for(const g of [0,1,3,9,64,257])for(const i of [66,67])for(const j of [66,67])for(const m of [0,1,2,3,4]){
        const id=['gap',mode,n,g,i,j,m].join('/')
        const marker=m===1?76:m===2?82:i!==66?-1:m===3?87:j!==66?-1:m===4?71:-1
        const xs=Array.from({length:g},(_,k)=>65+k%128)
        const input=[1,m,i,j,...Array(n).fill(65),0,...xs]
        const r=check(id,input,i===66&&j===66?'Y':'N',marker,n===128&&m===0&&j===66&&i===66)
        if(mode==='4K'&&n===128&&g===257&&!m&&i===66&&j===66)assert.ok(r.collections>=3&&r.reusedSlots>0,id)
    }
    // A long-lived pair alternates between equal and unequal short-lived
    // peers. A faulting final peer must not inherit an earlier success
    // when its address is recycled. The outer two survive all iterations.
    for(const n of [4,63,257,1024])for(const mix of [false,true])for(const m of [0,3,4]){
        const xs=Array.from({length:n},(_,k)=>mix?66+((k*13>>3)&1):66)
        if(m===3)xs[n-1]=68
        const id=['round',mode,n,+mix,m].join('/')
        const marker=m===3?83:m===4?71:-1
        const want=xs.slice().reverse().map(d=>d===66?'Y':'N').join('')
        const r=check(id,[2,m,...xs],want,marker,n===1024)
        if(mode==='4K'&&n===1024)assert.ok(r.collections>20&&r.reusedSlots>1000,id)
    }
}
assert.ok(stats.faults&&stats.scans>stats.cases&&stats.reused&&stats.demands)
console.log('PASS',stats)

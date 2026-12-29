import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

import {repeated as source} from './Examples.mjs'

const a=build(prior,source,'prior')
const b=build(current,source,'current')
const stats={cases:0,faults:0,demands:0,collections:0,reuse:0}
for(const [mode,old,now] of [['normal',a,b],['4K',frequentScans(a),frequentScans(b)]]){
    function compare(input,marker,want,id){
        const before=[],after=[]
        const r=run(old,input,50_000_000,undefined,undefined,before)
        const q=run(now,input,50_000_000,undefined,undefined,after)
        for(const v of [r,q]){
            assert.equal(v.status,+(marker>=0),id)
            assert.equal(v.marker,marker,id)
            assert.equal(v.output.toString(),marker>=0?'':want,id)
        }
        assert.deepEqual(after,before,id)
        stats.cases++;stats.faults+=q.status;stats.demands+=after.length
        stats.collections+=q.collections;stats.reuse+=q.reusedSlots
        if(input[0]===1&&iPrint(input)||input[0]===2&&input.length>=1026)
            console.log(id,r.steps,q.steps,r.allocated,q.allocated,r.heapPeak,q.heapPeak,r.stack,q.stack,old.length,now.length,q.collections,q.reusedSlots,after.length)
        return q
    }
    function iPrint([_,m,i,j,...xs]){return !m&&i===66&&j===66&&xs.length===8}
    for(const n of [0,1,3,5,8])for(const i of [66,67])for(const j of [66,67])for(let m=0;m<=7;m++){
        const id=['again',mode,n,i,j,m].join('/')
        const marker=m===1?76:m===2?82:i!==66?-1:m===3?87:j!==66?-1:[-1,76,82,87,81,77,78,89][m]
        const want=i===66&&j===66?'Y':'N'
        compare([1,m,i,j,...Array(n).fill(65)],marker,want,id)
    }
    for(const n of [2,31,127,257,1024])for(const m of [0,1]){
        const id=['round',mode,n,m].join('/')
        const xs=Array.from({length:n},(_,k)=>m?(k===n-1?66:67):66+((k*23>>3)&1))
        const q=compare([2,m,...xs],m?88:-1,xs.reverse().map(d=>d===66?'Y':'N').join(''),id)
        if(mode==='4K'&&n===1024)assert.ok(q.reusedSlots>1000&&q.collections>20,id)
    }
}
assert.ok(stats.faults&&stats.demands&&stats.collections>stats.cases&&stats.reuse)
console.log('PASS',stats)

import assert from 'node:assert/strict'
import {current, prior, run, read} from './Offline.mjs'

// Only the interval at ClaimSlot,Limit changes in the test copy.
// The measured compiler and its shipped programs keep their normal limit.
function smaller(g) {
    const small=Buffer.from(g)
    const boot=g.readUInt32LE(24)-g.readUInt32LE(g.readUInt32LE(32)+16)
    const candidates=[]
    for(let at=boot; at<g.length-8; at+=4){
        const lui=g.readUInt32LE(at),add=g.readUInt32LE(at+4)
        if ((lui&0xfffff07f)!==0x80037 || (add&0xfe00707f)!==0x33) continue
        const d=lui>>>7&31
        if(d===(add>>>7&31) && d===(add>>>20&31)) candidates.push(at)
    }
    assert.equal(candidates.length,1)
    const [at]=candidates
    small.writeUInt32LE(0x1000|(g.readUInt32LE(at)&4095),at)
    return small
}
const extra=JSON.parse(read('Inputs.json')).Extra
const spine=JSON.parse(read('Depth.json')).find(([name])=>name==='Spine')[1]
for(const [name,src] of [['extra',extra],['spine',spine]]) {
    const {output:a,status:sa}=run(prior,src)
    const {output:b,status:sb}=run(current,src)
    assert.equal(sa+sb,0)
    const g=smaller(b)
    let count=0,scans=0,reused=0
    for(const depth of [127,128,129,513,2049]) {
        const tail=Buffer.from(Array.from({length:depth},(_,i)=>(i*73+(i>>>8))&255))
        for(const tag of name==='extra'?[0,1,2,3,4,5,6,7,8,9,10,11]:[-1]){
            const data=tag<0?tail:Buffer.concat([Buffer.of(tag),tail])
            const old=run(a,data),now=run(g,data)
            for(const k of ['status','marker','output']) assert.deepEqual(now[k],old[k],[name,tag,depth,k].join('/'))
            count++;scans+=now.collections;reused+=now.reusedSlots
        }
    }
    assert.ok(scans>count && reused>0)
    console.log('PASS',name,{count,scans,reused})
}

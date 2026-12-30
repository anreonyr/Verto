import assert from 'node:assert/strict'
import {read,run,current,prior} from './Offline.mjs'
const checks=JSON.parse(read('Check.json'))
for(const c of checks){
    const {output:g,status}=run(current,c.source+'\n')
    assert.equal(status,0,c.name)
    const r=run(g,[])
    assert.equal(r.status,c.rc,c.name)
    assert.equal(r.output.toString('latin1'),c.expected,c.name)
    if(c.marker!=null) assert.equal(r.marker,c.marker,c.name)
    console.log(JSON.stringify([c.name,r.status,r.marker,r.output.toString('hex'),r.steps,r.allocated,r.heapPeak,r.stack,g.length]))
}
for(const m of [prior,current]){
    const {output:g,status}=run(m,'\nMain xs => xs\n')
    assert.equal(status,0)
    const all=Buffer.from(Array.from({length:256},(_,i)=>i))
    const result=run(g,all)
    assert.equal(result.status,0)
    assert.deepEqual(result.output,all)
}
console.log('PASS',checks.length,'programs, exit status and specified first failures, plus all 256 input octets')

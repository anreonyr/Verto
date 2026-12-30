import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {program} from './Offset.mjs'
import {index} from './Locations.mjs'
const src=program(1)
for(const [name,compiler] of [['v14',prior],['v15',current]]) {
    const m=build(compiler,src,name+' offset')
    for(const which of [0,2])for(const n of [512,4096,16384,65536]){
        const xs=Buffer.alloc(n+1,65)
        xs[0]=which
        const visits=new Uint32Array(m.length/4)
        const r=run(m,xs,600_000_000,undefined,visits)
        assert.equal(r.status,0)
        assert.equal(r.output.toString(),'N')
        assert.ok(r.stack<=24)
        assert.equal(visits[index('Shared,New')],0)
        assert.equal(visits[index('Hold')],1)
        console.log(name,which,n,r.steps,r.allocated,r.heapPeak,r.stack,m.length,r.collections)
    }
}
console.log('PASS 16')

import assert from 'node:assert/strict'
import {current,prior,run,build} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

// The outer comparison is suspended at its deepest head. The next
// comparison borrows all n links and opens both sets of delayed tails.
// No source-size change is needed to increase n.
const source=`

Main (i : xs) => Outer (Build (xs, 66), xs, i)
Outer (p, xs, i) => Same (((p : 65), (Build (xs, Probe (p, xs, i)) : 65)), ~, ~)
Probe (p, xs, i) => Echo (((p : 65), (Build (xs, i) : 65)), xs, ~)
Echo
    @(x, x) => 66
    _ => 70
Same
    @(x, x) => (89)
    _ => (78)
Build
    (~,p) => p
    ((x : xs),p) => Build (xs, (p : Hold x))
Hold x => x
`
import {sites} from './Positions.mjs'
for (const [name,c] of [['v14',prior],['v15',current]]){
    const m=build(c,source,name+' long')
    const [start,left,right,fork]=sites(m)
    let count=0
    for(const [mode,g] of [['normal',m],['4K',frequentScans(m)]]) {
        const depths=[1,2,3,64,128,256,512]
        if(mode==='normal')depths.push(1024)
        if(mode==='normal')depths.push(2048,4096,8192,16384,32768,65536)
        for(const n of depths){
            const visits=new Uint32Array(g.length/4)
            const xs=Buffer.alloc(n+1,65)
            xs[0]=66
            const r=run(g,xs,300_000_000,undefined,visits)
            assert.equal(r.status,0)
            assert.deepEqual(r.output,Buffer.of(89))
            console.log(name,mode,n,r.steps,r.allocated,r.heapPeak,r.stack,g.length,r.collections,visits[start],visits[left],visits[right],visits[fork])
            // A delay is opened once. Exactly two comparisons traverse
            // the whole input. Each has n pairs and its surrounding pair.
            assert.equal(visits[left],n+1)
            assert.equal(visits[right],2*n+3)
            assert.equal(visits[fork],2*n+2)
            assert.equal(visits[start],7*n+10)
            count++
        }
    }
    console.log('PASS',name,count)
}

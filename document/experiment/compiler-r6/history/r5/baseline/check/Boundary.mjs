import assert from 'node:assert/strict'
import {current,prior,run,build} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

// The same pair is now below both roots. The earlier traversal occupies
// its header. The second traversal must not overwrite that predecessor.
const source=`

Main xs => Outer ((Build (xs, 66) : 65), xs)
Outer (p, xs) => Same (((p : 65), ((Probe (p, xs) : 65) : 65)), ~, ~)
Probe (p, xs) => Echo (((p : 65), ((Build (xs, 66) : 65) : 65)), xs, ~)
Echo
    r :: @(x, x) => Return r
    _ => 66
Return (_, xs, _) => Build (xs, 66)
Same
    @(x, x) => (89)
    _ => (78)
Build
    (~,p) => p
    ((x : xs),p) => Build (xs, (p : Hold x))
Hold x => x
`
const invalid='\nMain xs => (65,(67,68),69)\n'
for(const [name,c] of [['v14',prior],['v15',current]]){
    const m=build(c,source,name+' nested')
    for (const [mode,g] of [['normal',m],['4K',frequentScans(m)]]) {
        for (const n of [1,64,128,256,512]) {
            const r=run(g,Buffer.alloc(n,65),100_000_000)
            assert.equal(r.status,0)
            assert.deepEqual(r.output,Buffer.of(89))
            console.log(name,mode,n,r.steps,r.allocated,r.heapPeak,r.stack,g.length,r.collections)
        }
    }
    // This is an invalid output element, not a Fault with a user sentinel.
    const g=build(c,invalid,name+' invalid')
    const {status,marker,output}=run(g,'AA')
    assert.equal(status,1)
    assert.equal(output.length,0)
    console.log('PASS',name,'invalid',status,'octets',output.length,'diagnostic',marker)
}

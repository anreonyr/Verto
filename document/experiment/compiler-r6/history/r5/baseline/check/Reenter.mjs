import assert from 'node:assert/strict'
import {current,prior,run,build} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

// The right head invokes a comparison that needs the left root again.
// A mismatch must be detected without forcing any later child.
const program=`
Main xs => Outer ((Build (xs, 66) : 65), xs)
Outer (p, xs) => Same ((p, (Probe (p, xs) : 65)), ~, ~)
Probe (p, xs) => Echo ((p, (Build (xs, 66) : 65)), xs, ~)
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
for(const [name,compiler] of [['v14',prior],['v15',current]]){
    for(const [key,s] of [['equal',program],['mismatch',program.replace('Echo ((p, (Build (xs, 66)', 'Echo ((p, (Build (xs, 67)')]]) {
        const g=build(compiler,s,name+' '+key)
        for(const [mode,elf] of [['normal',g],['4K',frequentScans(g)]]) {
            for(const n of [1,64,128,256,512,1024,4096]) {
                const r=run(elf,Buffer.alloc(n,65),150_000_000)
                assert.equal(r.status,0)
                assert.deepEqual(r.output,Buffer.of(key==='equal'?89:78))
                console.log(name,key,mode,n,r.steps,r.allocated,r.heapPeak,r.stack,g.length,r.collections)
            }
        }
    }
    console.log('PASS',name,28)
}

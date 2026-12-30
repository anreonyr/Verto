import assert from 'node:assert/strict'
import {current,prior,run,build} from './Offline.mjs'
import {sites} from './Positions.mjs'
import {frequentScans} from './Interval.mjs'

// k consecutive shared pairs. Vary the edge by which they are reached.
// In the failed case the outer rule must be free to try its other row.
const nest=(p,k)=>k?'('+nest(p,k-1)+' : 65)':p
function program(k,edge){
    const via=p=>edge==='head'?'(('+p+' : 70) : 71)':'((70 : '+p+') : 71)'
    return `
Main
    (i : xs) => Outer (${nest('Build (xs, 66)',k)}, xs, i)
Outer (p, xs, i) => Same ((${via('p')}, ${via(nest('Probe (p, xs, i)',k))}), ~, ~)
Probe (p, xs, i) => Echo ((${via('p')}, ${via(nest('Build (xs, i)',k))}), xs, ~)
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
}
for (const [name,c] of [['v14',prior],['v15',current]]) {
    let count=0
    for (const [k,edge] of [[1,'head'],[1,'tail'],[2,'head'],[3,'head']]) {
        const g=build(c,program(k,edge),[name,k,edge].join('/'))
        for (const [mode,m] of [['normal',g],['4K',frequentScans(g)]]) {
            const [start,left,right,fork]=sites(m)
            const depths=[1,64,128,256,512]
            if(k===2&&mode==='normal')depths.push(1024,8192,65536)
            for(const n of depths)for(const i of [66,67]) {
                const visits=new Uint32Array(m.length/4)
                const r=run(m,[i,...Array(n).fill(65)],150_000_000,undefined,visits)
                assert.equal(r.status,0,[name,k,edge,n,i].join('/'))
                assert.deepEqual(r.output,Buffer.of(i===66?89:78))
                count++
                if(i===66)console.log(name,k,edge,mode,n,r.steps,r.allocated,r.heapPeak,r.stack,m.length,r.collections,visits[start],visits[left],visits[right],visits[fork])
            }
        }
    }
    console.log('PASS',name,count)
}

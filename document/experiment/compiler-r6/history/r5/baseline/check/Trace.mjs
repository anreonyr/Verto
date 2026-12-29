import {index} from './Locations.mjs'
import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'
import {cases} from './Cases.mjs'

// Two different joins inside one comparison exhaust the adjacent
// destination. The mismatch must suppress the two faulting tails.
const saturated=`
Main (m,i : xs) => Outer ((Build (xs, i) : 85), xs, m, i)
Outer (p, xs, m, i) => Same (((p : 91), ((Probe (p,xs,m,i) : 85) : 91)), ~, ~)
Probe (p,xs,m,i) => Echo (((p : Gate (m,76)), ((p : 90) : Gate (m,82))), xs, i)
Echo
    @(x,x) => 70
    row => Done row
Done (_,xs,i) => Build (xs,i)
Gate
    (1,x) => Fault (~,(x))
    _ => 68
Fault (0,_) => 90
Same
    @(x,x) => (89)
    _ => (78)
Build
    (~,p) => p
    ((x : xs),p) => Build (xs, (p : Hold x))
Hold x => (x,x)
`
const mirrored=saturated.replace('((p : Gate (m,76)), ((p : 90) : Gate (m,82)))',
    '(((p : 90) : Gate (m,82)), (p : Gate (m,76)))')
assert.notEqual(mirrored,saturated)
const deferred=s=>s.replace('Build (xs, i)', 'Build (xs, Wait (i, m))')+
    '\nWait\n    (_, 2) => Fault (~,(83))\n    (i,_) => i\n'
let total=0,forced=0,joins=0,failed=0,extensions=0
for(const [kind,src] of [...cases,['offset',saturated],['mirror',mirrored],['wait',deferred(saturated)],['reverse',deferred(mirrored)]]){
    const a=build(prior,src,'v14/'+kind),b=build(current,src,'v15/'+kind)
    const wait=kind==="wait"||kind==="reverse"
    const shifted=wait||src===saturated||src===mirrored
    for(const mode of ['normal','4K']){
        const [old,now]=mode==='4K'?[a,b].map(frequentScans):[a,b]
        for(const n of [0,1,2,7,31,128,257,512])for(const i of [66,67])for(const m of [0,1,2]){
            const input=[m,i,...Array(n).fill(65)],id=[kind,mode,n,i,m].join('/')
            const x=[],y=[],v=new Uint32Array(now.length/4)
            const r=run(old,input,100_000_000,undefined,undefined,x)
            const s=run(now,input,100_000_000,undefined,v,y)
            assert.equal(r.status,s.status,id)
            assert.equal(r.marker,s.marker,id)
            assert.deepEqual(r.output,s.output,id)
            assert.ok(x.length>0&&x.every(k=>Number.isInteger(k)&&k>=0),id)
            assert.deepEqual(y,x,id)
            if(shifted){
                assert.equal(s.status,+(wait&&m===2),id)
                assert.equal(s.marker,wait&&m===2?83:-1,id)
                assert.equal(s.output.toString(),s.status?'':'Y',id)
                if(n>0)assert.ok(v[index('Hold')]>=2,id)
            }
            extensions+=v[index('Shared,New')]
            total++;failed+=s.status;forced+=y.length;joins+=v[index('Hold')]
            if(n===512&&i===66&&m===0)console.log(id,x.length,r.steps,s.steps,r.stack,s.stack,v[index('Hold')],r.allocated,s.allocated,r.heapPeak,s.heapPeak,old.length,now.length)
        }
    }
}
assert.ok(joins&&failed&&extensions===0)
console.log('PASS',{total,forced,joins,failed,extensions})

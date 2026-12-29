import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {index} from './Locations.mjs'

// One observer already holds X -> Y -> Z -> Q -> L. The inner visit
// reaches X from L, but reaches Y from Q. Marking through Q would erase
// the second observation's endpoint. Exercise both directions.
function source(flip){
    return `
Main (m : _) => Begin ((66 : 84),m)
Begin (x,m) => Next (x,(x : 81),m)
Next (x,y,m) => More (x,y,(y : (y : 82)),m)
More (x,y,q,m) => Finish (x,y,q,(x : q),m)
Finish (x,y,q,l,m) => Outer ((l,(x : (y : (((Probe (l,q,m) : 84) : 81) : 82)))),~,~)
Probe (l,q,m) => Inner ((${flip?'q,l':'l,q'}),m,~)
Inner
    @(x,x) => Fault (~,(77))
    (_,68,_) => Fault (~,(78))
    (_,m,_) => m
Fault (0,_) => 90
Outer
    @(x,x) => (89)
    _ => (78)
`
}
let cases=0, opens=0, stops=0
for(const flip of [false,true]){
    const s=source(flip)
    const a=build(prior,s,'v14 '+flip)
    const b=build(current,s,'v15 '+flip)
    for(const m of [66,67,68]){
        const x=[],y=[],visits=new Uint32Array(b.length/4)
        const p=run(a,[m],20000,undefined,undefined,x)
        const q=run(b,[m],20000,undefined,visits,y)
        for(const r of [p,q]){
            assert.equal(r.status,+(m===68))
            assert.equal(r.marker,m===68?78:-1)
            assert.equal(r.output.toString(),m===66?'Y':m===67?'N':'')
        }
        assert.deepEqual(x,y)
        assert.ok(visits[index('Twins,Check')]>0)
        assert.equal(visits[index('Twins,Mark')],0)
        assert.equal(visits[index('Back,Shared')],1)
        stops+=visits[index('Back,Shared')]; opens+=y.length; cases++
    }
}
console.log('PASS',{cases,stops,opens})

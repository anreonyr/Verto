import assert from 'node:assert/strict'
import {current,run,build} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

// Force allocation while two comparisons hold the same chain.
const program=`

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
Hold x => (x,x)
`
const m=frequentScans(build(current,program,'credit'))
const base=m.readUInt32LE(m.readUInt32LE(32)+16)
const boot=m.readUInt32LE(24)-base
const sites=[]
for(let off=boot;off<m.length-7;off+=4){
    const s=m.readUInt32LE(off), b=m.readUInt32LE(off+4)
    if((s&0x707f)===0x1013&&(b&0x707f)===0x6063&&(s>>>7&31)===(b>>>20&31))
        sites.push([off,s>>>20,b>>>15&31])
}
// Locate the four loan checks in the linked kernel. Replace only their
// branches by NOP in an in-memory control, leaving the shifts in place.
const matches=sites.filter(([off])=>[0,20,60,84].every((d,i)=>sites.some(
    ([q,bits,r])=>q===off+d&&bits===[61,30,60,29][i]&&r===sites.find(a=>a[0]===off)[2])))
assert.equal(matches.length,1)
const start=matches[0][0]
const control=Buffer.from(m)
for(const d of [4,24,64,88])control.writeUInt32LE(19,start+d)
for(const n of [64,128,256,512,1024,2048]){
    const xs=Buffer.alloc(n+1,65)
    xs[0]=66
    let expected
    for(const [name,g] of [['walk',control],['stop',m]]){
        const visits=new Uint32Array(m.length/4)
        const r=run(g,xs,200_000_000,undefined,visits)
        assert.equal(r.status,0)
        assert.deepEqual(r.output,Buffer.of(89))
        const data=[r.allocated,r.heapPeak,r.stack,r.collections]
        if(expected)assert.deepEqual(data,expected)
        expected=data
        const reads=visits[(start+16)/4]+visits[(start+80)/4]
        console.log(name,n,r.steps,reads,...data)
    }
}
console.log('PASS 12')

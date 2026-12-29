import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'
import {sites} from './Positions.mjs'

// Keep x alive while replacing y. The outer pair forces a recursive
// comparison even when x begins with an atom. An unequal head must
// prevent the fault in R. L and R have distinct first-error markers.
const program=`
Main (m : xs) => Round (xs,(66 : 84),m,~)
Round
    (~,_,_,out) => out
    ((d : xs),x,m,out) => Place ((xs,x,m),out,(L d : R d))
Place
    (args :: (_,x,0),out,y) => Judge (((x : 73),(y : 73)),args,out)
    (args :: (_,x,1),out,y) => Judge (((y : 73),(x : 73)),args,out)
Judge
    row :: @(x,x) => Yes row
    (_,args,out) => Again (args,(78 : out))
Yes (_,args,out) => Again (args,(89 : out))
Again ((xs,x,m),out) => Round (xs,x,m,out)
L
    67 => 67
    68 => (66 : 84)
    69 => Fault (~,(76))
    _ => 66
R
    66 => 84
    70 => 85
    71 => (84 : 66)
    72 => Fault (~,(82))
    _ => Fault (~,(90))
Fault (0,_) => 90
`
const before=build(prior,program,'v14')
const after=build(current,program,'v15')
const totals={cases:0,faults:0,mismatches:0,scans:0,reused:0,observations:0}

// Recover both comparison operands directly from the guest's loads.
// Each round compares two wrappers, then x and y. Neither stored proof
// metadata nor a particular lookup implementation is assumed.
function observe(elf,side,ds,marker,target){
    const [begin,,,fork]=sites(elf)
    const address=elf.readUInt32LE(80)+4*fork
    const regs=[begin,begin+2].map(i=>elf.readUInt32LE(i*4)>>>15&31)
    const trace=[],seen=new Map()
    const events={first:0,freed:0,claimed:0,again:0}
    let enters=0,anchor,hit,size=0,free=false
    const result=run(elf,[side,...ds],10_000_000,undefined,undefined,trace,
        (step,pc,lo,hi,reads,out,pages,returned)=>{
            if(target&&events.first&&!events.again&&returned.size!==size){
                size=returned.size
                assert.ok(!returned.has(anchor),'persistent operand released')
                const released=returned.has(target.y)
                if(free!==released){
                    free=released
                    if(free)events.freed=step
                    else events.claimed=step
                }
            }
            if(pc!==address||++enters%2)return
            const reg=i=>lo[i]+hi[i]*2**32
            const k=enters/2-1,x=reg(regs[side]),y=reg(regs[1-side])
            anchor??=x
            assert.equal(x,anchor)
            assert.notEqual(x,y)
            assert.ok(!returned.has(x)&&!returned.has(y))
            if(!hit&&seen.has(y))hit={first:seen.get(y),again:k,x,y}
            seen.set(y,k)
            if(target&&k===target.first){
                assert.equal(y,target.y)
                assert.equal(ds[k],66)
                events.first=step
                size=returned.size
            }
            if(target&&k===target.again){
                assert.deepEqual(hit,target)
                events.again=step
            }
        })
    assert.ok(trace.length&&result.collections>1&&result.reusedSlots>0)
    assert.equal(result.status,+(marker>=0))
    assert.equal(result.marker,marker)
    const want=Buffer.from(marker<0?ds.map(d=>d===66?89:78).reverse():[])
    assert.deepEqual(result.output,want)
    assert.ok(hit,'no recycled comparison operand')
    if(target){
        assert.equal(enters,2*(marker<0?ds.length:target.again+1))
        const times=Object.values(events)
        times.forEach((n,i)=>assert.ok(n>(times[i-1]??0),JSON.stringify(events)))
    }
    return {result,events,hit,trace}
}

for(const [mode,a,b,n] of [['normal',before,after,1024],['4K',frequentScans(before),frequentScans(after),128]]){
    for(const side of [0,1]){
        const ds=Array(n).fill(66)
        // Discover the first reappearance with all comparisons successful.
        // Only change the input octet for this exact subsequent occupation.
        const target=observe(b,side,ds,-1).hit
        for(const [d,marker] of [[66,-1],[67,-1],[68,-1],[69,76],[70,-1],[71,-1],[72,82]]){
            ds[target.again]=d
            const v=observe(a,side,ds,marker,target),w=observe(b,side,ds,marker,target)
            assert.deepEqual(v.trace,w.trace)
            if(d===69||d===72)console.log(mode,side,d,marker,target,w.events)
            totals.cases++;totals.faults+=w.result.status
            totals.mismatches+=+(d!==66&&marker<0)
            totals.scans+=w.result.collections
            totals.reused+=w.result.reusedSlots
            totals.observations+=w.trace.length
        }
    }
}
console.log('PASS',totals)

import assert from 'node:assert/strict'
import {source,current,prior,run,build} from './Offline.mjs'
import {layout,index} from './Locations.mjs'
import {program,between} from './Examples.mjs'
import {sites} from './Positions.mjs'
import {frequentScans} from './Interval.mjs'

const {labels,rows}=layout(source)
const guard=416+rows.findIndex(([op,x,y,k])=>op==='Bne'&&x==='Work'&&y==='PairTag'&&k?.join?.()==='Label,CompareTree,Same')*4
assert.ok(guard>labels.get('CompareTree,Fork'))
function disabled(elf){
    // Keep the name checks and writes in place. Prevent only the
    // branch from a successful lookup straight to the success path.
    const copy=Buffer.from(elf)
    assert.equal(copy.readUInt32LE(guard)&0x707f,0x1063)
    copy.writeUInt32LE(19,guard)
    return copy
}
const totals={cases:0,skips:0,priorForks:0,currentForks:0,extraWithoutHits:0,faults:0}
function sample(g,inp){
    const seen=new Uint32Array(g.length/4), trace=[]
    const r=run(g,inp,30000000,undefined,seen,trace)
    const pos=sites(g)[3]
    return {...r,trace,seen,forks:seen[pos],size:g.length}
}
function same(r,s){
    for (const k of ['output','status','marker','trace','allocated','heapPeak','collections','reusedSlots'])
        assert.deepEqual(r[k],s[k],k)
}
for(const gap of [0,1,2,3,8,16,32,64]){
    const src=between(gap)
    const old=build(prior,src,'prior '+gap),now=build(current,src,'current '+gap)
    assert.equal(sites(now)[3],index('Fork'))
    for(const [mode,a,b] of [['normal',old,now],['4K',frequentScans(old),frequentScans(now)]]){
        for(const d of [0,66]){
            const input=[d,...Array(128).fill(65)]
            const x=sample(a,input),y=sample(b,input),z=sample(disabled(b),input)
            same(x,y);same(y,z)
            assert.equal(y.output.toString(),d?'Y':'')
            assert.equal(y.status,+!d);assert.equal(y.marker,d?-1:83)
            assert.equal(y.trace.length,1)
            const skips=y.seen[guard/4]-y.seen[guard/4+1]
            assert.ok(skips>=0)
            totals.cases++;totals.faults+=y.status
            if(!d){assert.equal(skips,0);continue}
            console.log(['gap',mode,gap,x.steps,y.steps,z.steps,x.forks,y.forks,z.forks,skips,y.allocated,y.heapPeak,y.stack,x.size,y.size,y.collections].join(' '))
            assert.equal(skips,1)
            assert.equal(y.forks,132+gap*2)
            assert.equal(z.forks-y.forks,127)
            assert.equal(x.forks,y.forks)
            totals.skips+=skips;totals.priorForks+=x.forks;totals.currentForks+=y.forks;totals.extraWithoutHits+=z.steps-y.steps
        }
    }
}
const twins=program(true,false)
const a=build(prior,twins,'twins v14'),b=build(current,twins,'twins v15')
for(const depth of [1,2,3,4,8,12,16,24,48,96,192,384,768,1536]){
    const input=[0,66,...Array(depth).fill(65)]
    const x=sample(a,input),y=sample(b,input)
    same(x,y)
    assert.equal(y.status,0)
    assert.equal(y.output.toString(),'N')
    assert.equal(x.stack,64)
    assert.equal(y.stack,x.stack)
    assert.equal(y.forks,x.forks)
    assert.equal(y.seen[index('Twins')],2*depth-1)
    console.log('depth',depth,x.steps,y.steps,y.allocated,y.heapPeak,x.stack,y.stack,x.size,y.size,y.collections,x.forks,y.forks,y.seen[index('Twins')])
}
console.log('PASS',totals)

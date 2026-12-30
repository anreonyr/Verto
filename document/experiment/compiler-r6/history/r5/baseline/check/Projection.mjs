import assert from 'node:assert/strict'
import {build,current,prior,run,source} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'
import {layout,index} from './Locations.mjs'

// x and z are structurally equal. Each has two branches with the same
// descent pattern, ending at distinct leaves (66:84) and (i:84).
// Two suspended readers expose one leaf on each side. The inner test
// compares the whole heads first, then the selected leaves u and v.
// Equal depth is insufficient when the outermost branch differs.
// --copy places each leaf under eight fresh parents in a copied tail.
// First walk the new parents to locate the head, then follow the
// original linked path to verify both leaves select the same child.
const copies=process.argv.includes('--copy')?8:0
// --scale isolates the same-branch and different-branch paths as their
// lengths double. Count every projection step, including failed attempts.
const scale=process.argv.includes('--scale')
const wrap=k=>'('.repeat(copies)+k+' : 86)'.repeat(copies)
const program=`
Main (s,t,f,m,i : ds) => Base (ds,(66 : 84),(i : 84),(66 : 84),(i : 84),(s,t,f,m))
Base (ds,a,b,c,d,w) => Grow (ds,~,a,b,c,d,(a,b,c,d,w))
Grow
    ((65 : ds),path,a,b,c,d,w) => Grow (ds,(65 : path),(a : 85),(b : 85),(c : 85),(d : 85),w)
    ((66 : ds),path,a,b,c,d,w) => Grow (ds,(66 : path),(85 : a),(85 : b),(85 : c),(85 : d),w)
    (~,path,a,b,c,d,(u,v,q,r,w)) => Left ((a : b),(c : d),a,c,u,v,q,r,path,w)
Left
    (x,z,a,c,u,v,q,r,path,(0,t,f,m)) => Take (x,z,u,a,c,q,r,path,0,t,f,m)
    (x,z,a,c,u,v,q,r,path,(1,t,f,m)) => Take (x,z,v,a,c,q,r,path,1,t,f,m)
Take
    (x,z,u,a,c,q,r,path,s,0,f,m) => Start (x,z,u,q,a,c,path,s,0,f,m)
    (x,z,u,a,c,q,r,path,s,1,f,m) => Start (x,z,u,r,a,c,path,s,1,f,m)
Start (x,z,u,v,a,c,path,s,t,f,m) => Outer ((x,Wait (s,a,path,Next (x,z,u,v,c,path,t,f,m))),~,~)
Next (x,z,u,v,c,path,t,f,m) => Echo ((z,Wait (t,c,path,Probe (x,z,u,v,f,m))),~,~)
Wait
    (0,_,path,p) => (Follow (path,p) : Fault (~,(91)))
    (1,a,path,p) => (a : Follow (path,p))
Follow
    (~,p) => (p : Fault (~,(90)))
    ((65 : rest),p) => (Follow (rest,p) : Fault (~,(92)))
    ((66 : rest),p) => (85 : Follow (rest,p))
Probe
    (x,z,u,v,0,m) => Check ((((x : ${wrap('u')}) : Gate (m,76)),((z : ${wrap('v')}) : Gate (m,82))),m,~)
    (x,z,u,v,1,m) => Check ((((z : ${wrap('v')}) : Gate (m,82)),((x : ${wrap('u')}) : Gate (m,76))),m,~)
Check
    @(x,x) => 69
    (_,2,_) => Fault (~,(78))
    _ => 70
Gate
    (1,p) => Fault (~,(p))
    _ => 88
Echo
    @(x,x) => 69
    _ => 70
Fault (0,_) => 90
Outer
    @(x,x) => (89)
    _ => (78)
`
const a=build(prior,program,'v14'),b=build(current,program,'v15')
const {rows}=layout(source)
const begin=index('Twins,Tail'),old=index('Twins'),same=index('Same'),indexBegin=index('Twins,Begin')
const next=copies?index('Twins,Next'):-1
const exits=new Set(rows.flatMap((r,i)=>i+104>=begin&&i+104<old&&
    r.at(-1)?.join?.()==='Label,CompareTree,Same'?[i+104]:[]))
assert.ok(exits.size)
const cases={count:0,errors:0,opened:0,scans:0,reused:0,projected:0,declined:0}
const width=64
const mixed=length=>Array.from({length},(_,i)=>65+((i*13>>3)&1))
const paths=scale?[32,64,128,256,512,1024].map(mixed):
    [[65],[66],[65,66],[66,65],[65,66,65],[66,65,66],Array(8).fill(65),
     Array(8).fill(66),Array.from({length:16},(_,i)=>65+(i%2)),mixed(width)]
const modes=[['normal',a,b]]
if(!scale)modes.push(['4K',frequentScans(a),frequentScans(b)])
if(scale)console.log('mode length s t flip oldSteps newSteps allocated heapPeak oldStack newStack scans hits longest total')
for(const [mode,x,z] of modes){
    for(const ds of paths)for(const s of [0,1])for(const t of [0,1])
    for(const f of [0,1])for(const i of [66,67])for(const m of [0,1,2]){
        if(scale&&(s!==0||f!==0||i!==67||m!==0))continue
        const input=[s,t,f,m,i,...ds],id=[mode,...input].join('/')
        const expect=s===t||i===66
        const marker=m===1&&expect?(f?82:76):m===2&&!expect?78:-1
        const before=[],after=[]
        const ref=run(x,input,50_000_000,undefined,undefined,before)
        let climbs=0,maxClimbs=0,atClimb=0,last=-1,used=0,level=0,longest=0,total=0
        const examine=scale||(m===0&&ds.length===width&&i===67)
        const base=z.readUInt32LE(80)
        const trace=examine?(n,pc)=>{
            const at=(pc-base)/4
            if(at===begin){level=0;climbs=0}
            if(at===next)maxClimbs=Math.max(maxClimbs,++climbs)
            if(at===indexBegin){total++;longest=Math.max(longest,++level)}
            if(at===same&&exits.has(last)){used++;atClimb=climbs}
            last=at
        }:undefined
        const r=run(z,input,50_000_000,undefined,undefined,after,trace)
        for(const result of [ref,r]){
            assert.equal(result.status,+(marker>=0),id)
            assert.equal(result.marker,marker,id)
            assert.equal(result.output.toString(),marker>=0?'':'N',id)
        }
        assert.deepEqual(before,after,id)
        assert.ok(before.length>0,id)
        for(const k of ['allocated','heapPeak','collections','reusedSlots'])assert.equal(r[k],ref[k],id+'/'+k)
        if(examine){
            console.log(mode,ds.length,s,t,f,ref.steps,r.steps,r.allocated,r.heapPeak,ref.stack,r.stack,r.collections,used,longest,total)
            assert.equal(longest,ds.length+1,id)
            if(scale)assert.equal(total,ds.length+1,'repeated projection at depth '+ds.length+' branch '+t)
            assert.equal(used,+(s===t),id)
            if(copies){
                assert.ok(maxClimbs>=copies,id)
                if(used)assert.equal(atClimb,copies,id)
            }
            if(s===t)cases.projected++
            else cases.declined++
            if(mode==='4K')assert.ok(r.collections>1&&r.reusedSlots>0,id)
        }
        cases.count++;cases.errors+=r.status;cases.opened+=after.length
        cases.scans+=r.collections;cases.reused+=r.reusedSlots
    }
}
assert.ok(cases.projected&&cases.declined)
if(scale)assert.equal(cases.count,paths.length*2)
else assert.ok(cases.errors)
console.log('PASS',cases)

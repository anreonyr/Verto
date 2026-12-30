import assert from 'node:assert/strict'
import {source,prior,current,build,run} from './Offline.mjs'
import {layout} from './Locations.mjs'
import {frequentScans} from './Interval.mjs'

// Compare x with y, then y with z. Drop y immediately or retain it across
// a first traversal. Compare only x and z after the last traversal.
const program=`
Main (m : xs) => Begin ((Gate (m,1,76,66) : 84),(Gate (m,2,82,66) : 84),(Gate (m,3,87,66) : 84),xs,m)
Begin (x,y,z,xs,m) => Bind (((x : (y : Gate (m,4,71,88))),(y : (z : Gate (m,4,72,88)))),(x,y,z,xs,m),~)
Bind
    row :: @(x,x) => Keep row
    _ => Fault (~,(90))
Keep (_,args,_) => Prepare args
Prepare
    (x,y,z,xs,6) => Pin (xs,x,y,z,~)
    (x,_,z,xs,7) => Drain (xs,z,x,7,~)
    (x,_,z,xs,m) => Drain (xs,x,z,m,~)
Pin
    ((h : xs),x,y,z,out) => Pin (xs,x,y,z,(h : out))
    (~,x,y,z,out) => Check (((y : Gate (0,1,90,88)),(z : Gate (0,1,91,88))),(x,z,out),~)
Check
    row :: @(x,x) => Held row
    _ => Fault (~,(92))
Held (_,args,_) => Carry args
Carry (x,z,xs) => Drain (xs,x,z,6,~)
Drain
    ((h : xs),x,z,m,out) => Drain (xs,x,z,m,(h : out))
    (~,x,z,m,out) => Verify (((x : Gate (m,5,67,88)),(z : Gate (m,5,69,88))),out,~)
Verify
    row :: @(x,x) => Done row
    _ => Fault (~,(91))
Done (_,out,_) => (89 : out)
Gate
    (1,1,n,_) => Fault (~,(n))
    (2,2,n,_) => Fault (~,(n))
    (3,3,n,_) => Fault (~,(n))
    (4,4,n,_) => Fault (~,(n))
    (5,5,n,_) => Fault (~,(n))
    (_,_,_,v) => v
Fault (0,_) => 90
`
const old=build(prior,program,'v14')
const now=build(current,program,'v15')
const {labels,rows}=layout(source)
const base=now.readUInt32LE(now.readUInt32LE(32)+16)
const reg={}
rows.forEach(([f,x,y],i)=>{
    if(f!=='Addi'&&f!=='Ld')return
    const bits=now.readUInt32LE(416+4*i)
    reg[x]=bits>>>7&31
    reg[y]=bits>>>15&31
})
// Derive evidence from actual headers, not a predicted allocation order.
const pairTag=base+labels.get('PairTag')
const release=rows.flatMap(([op,x,y,k],i)=>op==='Sd'&&x==='Free'&&y==='Limit'&&k==='0'?[416+i*4]:[])
assert.equal(release.length,2)
const p=k=>base+labels.get('CompareTree,'+k)
const freed=release.map(off=>base+off)
const done=base+labels.get('Release,Back'),claim=base+labels.get('ClaimSlot,New')
const first=p('Back,Check'),join=p('Mark,End'),fork=p('Fork'),same=p('Same')
const watch=new Set([first,join,fork,same,claim,done,...freed])
function witness(m){
    let x,y,z,name,oldHeader,kept=0,pair=0,triple=0
    const events={first:0,joined:0,freed:0,reused:0,changed:0,lookup:0,hit:0}
    function observe(n,pc,lo,hi,reads,out,pages,returned){
        if(events.hit)return
        if(events.lookup)assert.ok(pc===same||pc>=fork&&pc<p('Fork,Mark'),'unexpected second traversal')
        if(!watch.has(pc)&&(!events.reused||events.changed))return
        const val=k=>lo[reg[k]]+hi[reg[k]]*4294967296
        const read=p=>pages[Math.floor(p/1048576)][(p&1048575)>>>2]
        function id(p){
            assert.ok(!returned.has(p))
            assert.equal(read(p),pairTag)
            const high=read(p+4)
            assert.ok(high>0&&!(high&1)&&high<2**24)
            return high/2
        }
        function check(...nodes){
            assert.equal(new Set(nodes).size,nodes.length)
            for(const node of nodes)assert.equal(id(node),name)
        }
        const a=val('First'),b=val('Second')
        if(!x){
            if(pc!==first)return
            x=a;y=b
            name=id(x)
            check(x,y)
            events.first=n
            return
        }
        if(!z){
            if(pc!==join)return
            assert.equal(a,y)
            z=b
            check(x,y,z)
            events.joined=n
            return
        }
        if(!events.freed&&freed.includes(pc)&&val('Limit')===y){
            assert.equal(pc,freed[+(m===6)])
            check(x,y,z)
            events.freed=n
        }
        if(pc===done){
            if(events.freed){
                check(x,z)
                if(!events.reused)assert.ok(returned.has(y))
                pair++
            }else{
                check(x,y,z)
                triple++
            }
        }
        if(pc===claim&&val('Work')===y&&!events.reused){
            assert.ok(events.freed&&!returned.has(y))
            assert.equal(read(y+4)>>>1,0)
            oldHeader=read(y)
            events.reused=n
        }
        if(events.reused&&!events.changed&&read(y)!==oldHeader){
            assert.ok(!returned.has(y))
            assert.notEqual(read(y+4),2*name)
            events.changed=n
        }
        if(pc===fork&&a===y&&b===z&&!events.freed)kept=n
        if(a!==(m===7?z:x)||b!==(m===7?x:z))return
        if(pc===fork){
            check(x,z)
            assert.ok(events.reused)
            events.lookup=n
        }
        if(pc===same){
            assert.ok(events.lookup)
            check(x,z)
            events.hit=n
        }
    }
    function check(){
        const order=Object.values(events)
        order.forEach((n,i)=>assert.ok(n>(order[i-1]??0),JSON.stringify(events)))
        assert.ok(pair>0&&pair+triple>1)
        if(m===6)assert.ok(triple>1&&events.joined<kept&&kept<events.freed)
        console.log('member',m,{...events,name,triple,pair})
    }
    return {observe,check}
}
let cases=0,faults=0,demands=0
for(const [mode,a,b] of [['normal',old,now],['4K',frequentScans(old),frequentScans(now)]]){
    for(const n of [1,257,1024])for(let m=0;m<=7;m++){
        const id=[mode,n,m].join('/')
        const xs=Array.from({length:n},(_,k)=>65+k%20)
        const input=[m,...xs],before=[],after=[]
        const marker=[-1,76,82,87,71,67,-1,-1][m]
        const want=Buffer.from(marker>=0?[]:[89,...(m===6?xs:xs.slice().reverse())])
        const test=mode==='4K'&&n===1024&&[0,5,6,7].includes(m)?witness(m):null
        const v=run(a,input,5_000_000,undefined,undefined,before)
        const w=run(b,input,5_000_000,undefined,undefined,after,test?.observe)
        for(const r of [v,w]){
            assert.equal(r.status,+(marker>=0),id)
            assert.equal(r.marker,marker,id)
            assert.deepEqual(r.output,want,id)
        }
        assert.ok(before.length,id)
        assert.deepEqual(after,before,id)
        test?.check()
        cases++;faults+=w.status;demands+=before.length
    }
}
console.log('PASS',{cases,faults,demands})

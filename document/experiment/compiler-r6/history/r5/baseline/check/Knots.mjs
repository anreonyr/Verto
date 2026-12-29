import {checkPair,childAt} from './Pairs.mjs'
import {sites} from './Positions.mjs'
import {layout,index} from './Locations.mjs'
import assert from 'node:assert/strict'
import {source,prior,current,run,build} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

// Each of d waiting comparisons owns one parent. The innermost comparison
// reaches all d parents by a different path, then opens n delayed tails on
// each side. The n delayed children must not cause n walks of the prefix.
function program(reverse){
    const old='(a : Gate (m,1,76))'
    const fresh='(Wrap (old,(Build (xs,i,m,84) : 85)) : Gate (m,1,82))'
    const pair=reverse?[fresh,old].join(','):[old,fresh].join(',')
    return `
Main (m,i : stream) => Split (stream,~,m,i)
Split
    ((0 : xs),ds,m,i) => Old ((Build (xs,66,m,83) : 85),xs,ds,m,i)
    ((d : stream),ds,m,i) => Split (stream,(d : ds),m,i)
Old (p,xs,ds,m,i) => Same (((p : Gate (m,4,77)),((First (p,xs,ds,~,m,i,Build (xs,66,m,89)) : 85) : Gate (m,4,78))),~,~)
First
    (p,xs,~,old,m,i,next) => Probe (p,xs,old,m,i,next)
    (p,xs,(d : ds),old,m,i,next) => Middle ((p : d),xs,ds,(d : old),m,i,next,p,d)
Middle (a,xs,ds,old,m,i,next,p,d) => Echo (((a : Gate (m,3,79)),((First (a,xs,ds,old,m,i,p) : d) : Gate (m,3,80))),next,~)
Probe (a,xs,old,m,i,next) => Echo ((${pair}),next,~)
Wrap
    (~,p) => p
    ((d : ds),p) => (Wrap (ds,p) : d)
Echo
    row :: @(x,x) => Deliver row
    _ => 70
Deliver (_,next,_) => next
Gate
    (#k,#k,x) => Fault (~,(x))
    _ => 68
Fault (0,_) => 90
Same
    @(x,x) => (89)
    _ => (78)
Build
    (~,p,_,_) => p
    ((x : xs),p,m,r) => Build (xs,(p : Hold (m,r,x)),m,r)
Hold
    (2,r,x) => Fault (~,(r))
    (_,_,x) => (x,x)
`
}

import {extensionSite} from './Prior.mjs'
let bindings=0,extensions=0,count=0,failures=0,pending=0,opens=0,roots=0,collections=0
for(const reverse of [false,true]){
    const src=program(reverse)
    const label=reverse?'reverse':'forward'
    const a=build(prior,src,'v14 '+label)
    const b=build(current,src,'v15 '+label)
    const start=extensionSite(a)
    for(const mode of ['normal','4K']){
        const [old,now]=mode==='normal'?[a,b]:[a,b].map(frequentScans)
        const boot=now.readUInt32LE(24)-now.readUInt32LE(now.readUInt32LE(32)+16)
        const tag=now.readUInt32LE(boot-136)
        function check(d,n,m,i,report=false){
            const id=[label,mode,d,n,m,i].join('/')
            const ds=Array.from({length:d},(_,j)=>94+j%7)
            const xs=Array.from({length:n},(_,j)=>(197*j+33)&255)
            const input=[m,i,...ds,0,...xs]
            // A mismatch at the bottom precedes every tail and gate.
            // Otherwise the chosen fault belongs to the first eligible
            // reader, from inside to outside and from left to right.
            const marker=i!==66?-1:m===1?(reverse?82:76):
                m===2&&n?(reverse?84:83):m===3&&d?79:m===4?77:-1
            const want=marker<0?(i===66?'Y':'N'):''
            const v=new Uint32Array(old.length/4),before=[],after=[]
            const r=run(old,input,180_000_000,undefined,v,before)
            const visits=new Uint32Array(now.length/4)
            const q=run(now,input,180_000_000,({status,peek,heapBase,frontier,returned})=>{
                if(status)return
                for(let p=heapBase;p<frontier;p+=32){
                    if(returned.has(p)||peek(p)!==tag)continue
                    checkPair(peek,p,tag,heapBase,frontier,returned,id)
                    for(const off of [8,16]){
                        const child=childAt(peek,p,off)
                        assert.ok(child%8===0&&child<frontier&&!returned.has(child),id)
                    }
                    roots++
                }
            },visits,after)
            assert.equal(visits[index('Shared,New')],0,id)
            if(!q.status)assert.equal(visits[index('Shared,Ready')],visits[index('Back,Local')],id)
            for(const g of [r,q]){
                assert.equal(g.status,+(marker>=0),id)
                assert.equal(g.marker,marker,id)
                assert.equal(g.output.toString(),want,id)
            }
            assert.deepEqual(after,before,id)
            assert.ok(before.length>0,id)
            const used=visits[index('Shared,Ready')],grown=visits[index('Shared,New')]
            bindings+=used;extensions+=grown
            assert.equal(v[start],grown,id)
            assert.equal(v[index('Shared,Ready')],used,id)
            if(report){
                if(process.argv.includes('--profile')){
                    const [x,y]=[old,now].map(sites)
                    const event=k=>visits[index(k)]
                    const probes=['Same,Fork','Hit','Bound,More','Shared,Next','Shared,Ready',
                        'Back,Local','Back,Next','Back,Twins','Back,Hit','Twins,Hit','Twins,Check']
                    const {labels,pc}=layout(source)
                    assert.deepEqual(old.subarray(boot,pc),now.subarray(boot,pc))
                    const ends=['Complete,Mark','Complete,Ready','Complete,PairTag']
                    console.log('complete',id,...ends.flatMap(k=>[k,v[labels.get(k)/4],visits[labels.get(k)/4]]))
                    console.log('edges',id,...probes.flatMap(k=>[k,v[index(k)],event(k)]))
                    console.log('profile',id,'begin',v[x[0]],visits[y[0]],'fork',v[x[3]],visits[y[3]],
                        'borrowed',event('Fork,More'),'lookup',event('Fork,Mark'),
                        'overlap',event('Twins,Tail'),'walk',event('Twins,Begin'),
                        'inherited',event('Mark,Same'),'new',event('Mark,New'))
                }
                for(const [version,g,length] of [['v14',r,old.length],['v15',q,now.length]])
                    console.log(version,id,g.steps,g.allocated,g.heapPeak,g.stack,length,g.collections,before.length,
                        'bindings',version==='v14'?v[index('Shared,Ready')]:used)
            }
            pending+=v[start];opens+=before.length;collections+=q.collections
            count++;failures+=+(marker>=0)
        }
        for(const d of [0,1,2,8])for(const n of [0,1,7,32,64])
            for(const m of [0,1,2,3,4])for(const i of [66,67])check(d,n,m,i)
        for(const d of [1,8,32])check(d,128,0,66,true)
        if(mode==='normal')check(8,512,0,66,true)
    }
}
assert.ok(bindings>0&&extensions===0&&pending===0&&failures>0&&roots>0&&collections>count)
console.log('PASS',{count,failures,opens,pending,bindings,extensions,roots,collections})

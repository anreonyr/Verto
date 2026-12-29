import {checkPair} from './Pairs.mjs'
import {extensionSite,observationOrder} from './Prior.mjs'
import {index} from './Locations.mjs'
import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

// Two moving loop arguments leave a slot above the pending return.
// The same loop with only one argument keeps it in the register.
function program(tail,flip,blocked) {
    const edge=x=>tail?'(Hold 86 : '+x+')':'('+x+' : Hold 86)'
    const pair=(x,y,g,l,r)=>'(('+edge(x)+' : Gate (m,'+g+','+l+')),('+edge(y)+' : Gate (m,'+g+','+r+')))'
    const outer=pair('p',edge('Probe (p,xs,i,m)'),1,77,78)
    const q=edge('Build (xs,i)')
    const inner=flip?pair(q,'p',2,76,82):pair('p',q,2,76,82)
    const args=blocked?'(xs,xs)':'xs'
    const from=blocked?'((_ : left),(_ : right))':'(_ : left)'
    const to=blocked?'(left,right)':'left'
    return `
Main (m,i : xs) => Outer (${edge('Build (xs,66)')},xs,i,m)
Outer (p,xs,i,m) => Same (${outer},~,~)
Same
    @(x,x) => (89)
    _ => (78)
Probe (p,xs,i,m) => Echo (${inner},${args},xs)
Echo
    (pair,${from},xs) => Echo (pair,${to},xs)
    row :: @(x,x) => Done row
    _ => 70
Done (_,_,xs) => Build (xs,66)
Gate
    (1,1,x) => Fault (~,(x))
    (2,2,x) => Fault (~,(x))
    _ => 91
Fault (0,_) => 90
Build
    (~,p) => p
    ((x : xs),p) => Build (xs,(p : Hold x))
Hold x => x
`
}
const order=observationOrder()
for(const [version,c] of [['v14',prior],['v15',current]]){
    let count=0,failures=0,scans=0,reuse=0,extensions=0,pairs=0
    for(const tail of [false,true])for(const flip of [false,true])for(const blocked of [false,true]){
        const name=[version,tail?'tail':'head',flip?'right':'left',blocked?'blocked':'free'].join('/')
        const g=build(c,program(tail,flip,blocked),name)
        const counter=version==='v14'?extensionSite(g):index('Shared,New')
        for(const [mode,elf] of [['normal',g],['4K',frequentScans(g)]]) {
            const boot=elf.readUInt32LE(24)-elf.readUInt32LE(elf.readUInt32LE(32)+16)
            const tag=elf.readUInt32LE(boot-136)
            for(const n of [0,1,2,31,128,257,512])for(const i of [66,67])for(const m of [0,1,2]){
                const id=[name,mode,n,i,m].join('/')
                const observed=[]
                const visits=new Uint32Array(elf.length/4)
                const input=[m,i,...Array.from({length:n},(_,j)=>(197*j+33)&255)]
                const r=run(elf,input,100_000_000,({status,peek,heapBase,frontier,returned})=>{
                    if(status)return
                    for(let a=heapBase;a<frontier;a+=32) {
                        if(returned.has(a)||peek(a)!==tag)continue
                        checkPair(peek,a,tag,heapBase,frontier,returned,id,version)
                        pairs++
                    }
                },visits,observed)
                order.sample(id,observed)
                const fail=i===66&&m!==0
                assert.equal(r.status,+fail,id)
                assert.equal(r.marker,fail?m===1?77:76:-1,id)
                assert.equal(r.output.toString(),fail?'':i===66?'Y':'N',id)
                const hits=visits[counter]
                assert.equal(hits,0,id)
                if(n===512&&m===0&&i===66)console.log(id,r.steps,r.allocated,r.heapPeak,r.stack,g.length,r.collections,hits)
                count++;failures+=+fail;scans+=r.collections;reuse+=r.reusedSlots;extensions+=hits
            }
        }
    }
    assert.ok(scans>count&&reuse>0)
    console.log('PASS',version,{count,failures,scans,reuse,extensions,pairs})
}
order.verify()

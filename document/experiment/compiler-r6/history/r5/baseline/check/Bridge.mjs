import {checkPair,childAt} from './Pairs.mjs'
import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

// Each letter gives the edge to follow from the outside in. The other
// child is delayed too, so the reader suspends before and after a crossing.
const wrap=(x,path)=>[...path].reduceRight((p,d,j)=>d==='H'
    ? '('+p+' : Hold '+(40+j)+')'
    : '(Hold '+(40+j)+' : '+p+')',x)
const pair=(a,b,flip)=>flip?[b,a]:[a,b]
function program({path,outer,inner,flip,swap,third,both}){
    const [a,b]=pair(wrap('p',outer),wrap(wrap('Probe (p,xs,i,m)',path),outer),flip)
    const middle=both?'Last (p,q,xs)':third?'Middle (p,xs,i)':'Build (xs,i)'
    const [l,r]=pair(wrap(both?'q':'p',inner),wrap(wrap(middle,path),inner),swap)
    // The same subtree has different predecessors at each depth. Middle
    // opens yet another comparison before the first two can finish.
    return `
Main (m,i : xs) => Outer (${wrap('Build (xs,66)',path)},xs,i,m)
Outer (p,xs,i,m) => Check (((${a} : Gate (m,1,77)),(${b} : Gate (m,1,78))),p,~)
Check
    row :: @(x,x) => Yes row
    row => No row
Yes (_,p,_) => Flat (89,p,p)
No (_,p,_) => Flat (78,p,p)
Flat #xs => xs
${both?`Probe (p,xs,i,m) => Nested (p,${wrap('Build (xs,i)',path)},xs,m)
Last (p,q,xs) => Echo (((p : 95),(q : 95)),xs,~)
Nested (p,q,xs,m)`:'Probe (p,xs,i,m)'} => Echo (((${l} : Gate (m,2,76)),(${r} : Gate (m,2,82))),xs,~)
Gate
    (1,1,x) => Fault (~,(x))
    (2,2,x) => Fault (~,(x))
    _ => 91
Fault (0,_) => 90
${third?`Middle (p,xs,i) => Echo (((${wrap('Build (xs,i)',path)} : 81),(p : 81)),xs,~)`:''}
Echo
    row :: @(x,x) => Done row
    _ => 70
Done (_,xs,_) => Build (xs,66)
Build
    (~,p) => p
    ((x : xs),p) => Build (xs,(p : Hold x))
Hold x => x
`
}
// Independently enumerate the leaves in output order. Every T supplies a
// prefix leaf. Every H supplies a suffix leaf in reverse nesting order.
function leaves(path,xs){
    const pre=[],post=[]
    for(let j=0;j<path.length;j++) (path[j]==='T'?pre:post).push(40+j)
    return [...pre,66,...xs,...post.reverse()]
}
const cases=[
    {path:'HTTHHTH',outer:'HT',inner:'TTH',flip:false,swap:true},
    {path:'THTHTTT',outer:'THT',inner:'H',flip:true,swap:false},
    {path:'HHHTHHT',outer:'H',inner:'HTTH',flip:true,swap:true,third:true},
    {path:'TTHTTHH',outer:'TH',inner:'THHT',flip:false,swap:false,third:true},
    // Last compares p and q while two distinct readers own their paths.
    {path:'HTTHTHT',outer:'HHT',inner:'T',flip:false,swap:true,both:true},
    {path:'TTHTTTH',outer:'TH',inner:'HTT',flip:true,swap:false,both:true},
]
for(const [version,c] of [['v14',prior],['v15',current]]){
    let count=0,faults=0,scans=0,reused=0,pairs=0
    for(const spec of cases){
        const {path}=spec
        const g=build(c,program(spec),version+'/'+path)
        for(const [mode,m] of [['normal',g],['4K',frequentScans(g)]]) {
            for(const n of [0,1,2,31,127,128,129,257]){
                const xs=Array.from({length:n},(_,j)=>(j*197+33)&255)
                const p=leaves(path,xs)
                for(const i of [66,67])for(const gate of [0,1,2]){
                    const id=[version,path,mode,n,i,gate].join('/')
                    const equal=i===66
                    // An earlier mismatch suppresses every gate. If both sides
                    // agree the first left fault wins, inner before outer.
                    const marker=equal&&gate?(gate===1?77:76):-1
                    const want=marker<0?[equal?89:78,...p,...p]:[]
                    const boot=m.readUInt32LE(24)-m.readUInt32LE(m.readUInt32LE(32)+16)
                    const empty=m.readUInt32LE(boot-160),tag=m.readUInt32LE(boot-136)
                    const r=run(m,[gate,i,...xs],100_000_000,({status,peek,heapBase,frontier,returned})=>{
                        if(status)return
                        assert.equal(peek(empty+16),empty,id)
                        assert.equal(peek(empty+20),0,id)
                        for(let p=heapBase;p<frontier;p+=32) {
                            if(returned.has(p)||peek(p)!==tag)continue
                            checkPair(peek,p,tag,heapBase,frontier,returned,id,version)
                            for(const off of [8,16]){
                                const child=childAt(peek,p,off,version)
                                assert.ok(child>=empty&&child<frontier&&child%8===0,id)
                                assert.ok(!returned.has(child),id)
                            }
                            pairs++
                        }
                    })
                    assert.equal(r.status,+(marker>=0),id)
                    assert.equal(r.marker,marker,id)
                    assert.deepEqual(r.output,Buffer.from(want),id)
                    count++; faults+=+(marker>=0); scans+=r.collections; reused+=r.reusedSlots
                    if(gate===0&&equal&&n>=128)
                        console.log(version,path,mode,n,r.steps,r.allocated,r.heapPeak,r.stack,g.length,r.collections)
                }
            }
        }
    }
    assert.ok(scans>count&&reused>0)
    assert.ok(pairs>1000)
    console.log('PASS',version,{count,faults,scans,reused,pairs})
}

import {sites as sitesOfPair} from './Positions.mjs'
import {checkPair,childAt} from './Pairs.mjs'
import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

// Both older readers descend the same unfolded tree. One can reach the
// next x in two steps while the other reaches z in one. Input chooses
// both turns independently at each fork. Codes 65..68 select HH, HT,
// TH, TT. Only the readers use the codes. Trees x and z always have
// the same shape, node payloads and sharing pattern for a given i,n.
function source(reverse) {
    const pair=reverse?'(z : Gate (m,82)),(x : Gate (m,76))':'(x : Gate (m,76)),(z : Gate (m,82))'
    const waiting=(name,b,code)=>`
${name}
    (_,~,r,_) => r
    (((x : d) : q),(65 : ds),r,m) => ((${name} (x,ds,r,m) : After (m,${code},d)) : q)
    (((x : d) : q),(${b} : ds),r,m) => ((${name} (x,ds,r,m) : After (m,${code},d)) : q)
    ((w : q),(_ : ds),r,m) => (w : ${name} (q,ds,r,m))
`
    return `
Main (m,i : input) => Split (input,~,m,i)
Split
    ((0 : fuel),xs,m,i) => Build (xs,(Wait (fuel,m,~) : 84),(i : 84),~,m)
    ((d : input),xs,m,i) => Split (input,(d : xs),m,i)
Wait
    (~,2,_) => Fault (~,(83))
    (~,_,buf) => Pick buf
    ((x : xs),m,buf) => Wait (xs,m,(x : buf))
Pick
    ~ => 66
    (_ : xs) => Pick xs
Build
    (~,x,z,ds,m) => Outer ((x,Left (x,ds,Second (x,z,ds,m),m)),~,~)
    ((d : xs),x,z,ds,m) => Build (xs,((x : 65) : x),((z : 65) : z),(d : ds),m)
${waiting('Left',66,74)}
Second (x,z,ds,m) => Mid ((z,Right (z,ds,Probe (x,z,m),m)),m,~)
${waiting('Right',67,73)}
Probe (x,z,m) => Echo ((${pair}),m,~)
After
    (5,n,_) => Fault (~,(n))
    (6,_,_) => 69
    (_,_,d) => d
Gate
    (1,n) => Fault (~,(n))
    _ => 88
Echo
    row :: @(x,x) => Return row
    _ => 70
Return
    (_,3,_) => Fault (~,(87))
    _ => (66 : 84)
Mid
    row :: @(x,x) => Finish row
    _ => 71
Finish
    (_,4,_) => Fault (~,(89))
    _ => (66 : 84)
Fault (0,_) => 90
Outer
    @(x,x) => (89)
    _ => (78)
`
}

import {extensionSite} from './Prior.mjs'
import {index} from './Locations.mjs'
// Recover three sites in the prior ELF. On the two skew witnesses the
// pending calls and innermost operands coincide. Their next demands do not.
function checkOrder(elf,site){
    const w=new Uint32Array(elf.buffer,elf.byteOffset,elf.length/4)
    const rd=x=>x>>>7&31,rs=x=>x>>>15&31,rt=x=>x>>>20&31
    const fmt=i=>w[i]&0xfff0707f,one=f=>{
        const sites=[]
        for(let i=0;i<w.length;i++)if(f(i))sites.push(i)
        assert.equal(sites.length,1,sites)
        return sites[0]
    }
    const base=elf.readUInt32LE(elf.readUInt32LE(32)+16)
    const stack=rd(w[site+8])
    const load=one(i=>(w[i]&0x707f)===0x3003&&rd(w[i])===stack)
    const origin=elf.readUInt32LE(w[load]>>20)
    const root=one(i=>fmt(i)===19&&fmt(i+1)===19&&rs(w[i])===rs(w[i+1])&&
        fmt(i+2)===0x3d01013&&fmt(i+4)===0x3c01013&&fmt(i+6)===0x1e01013)
    const first=rs(w[root+6])
    const fork=sitesOfPair(elf)[3]
    assert.equal(rs(w[fork]),first)
    const second=rt(w[fork])
    const gate=elf.readUInt32LE(elf.readUInt32LE(24)-base-8)+12
    const dest=i=>base+4*i+((w[i]>>31<<20)|(w[i]&1044480)|(w[i]>>>9&2048)|(w[i]>>>20&2046))
    const open=one(i=>fmt(i-3)===0x1e01013&&rs(w[i-1])===stack&&dest(i+1)===gate&&(fmt(i)>>>0)===0xff800013&&rd(w[i])===rs(w[i])&&rd(w[i])!==stack&&
        (w[i+1]&4095)===111)
    const back=rd(w[open])
    const tr=[66,67].map(d=>{
        const roots=[],trace=[]
        const r=run(elf,[5,66,d,d,d,0],100000,undefined,undefined,trace,(n,pc,lo,hi)=>{
            const reg=i=>lo[i]+4294967296*hi[i]
            if(pc===base+root*4)roots.push([reg(stack)-origin,reg(back),reg(first),reg(second)])
        })
        // The first three entries introduce comparisons. A saved
        // name can bring the middle or outer comparison back to Root.
        const calls=roots.slice(0,3)
        assert.equal(new Set(calls.map(x=>x[1])).size,3)
        const returns=roots.slice(3).map(x=>calls.findIndex(y=>y[1]===x[1]))
        assert.deepEqual(returns,d===66?[1,0]:[1])
        assert.deepEqual(calls.map(x=>x[0]),[8,24,40])
        assert.equal(r.marker,d===66?74:73)
        return {roots:calls,returns,trace,marker:r.marker}
    })
    assert.deepEqual(tr[0].roots.map(x=>x.slice(0,2)),tr[1].roots.map(x=>x.slice(0,2)))
    assert.deepEqual(tr[0].roots[2],tr[1].roots[2])
    assert.notDeepEqual(tr[0].trace,tr[1].trace)
    return tr
}
const directions=[65,66,67,68]
const triples=directions.flatMap(a=>directions.flatMap(b=>directions.map(c=>[a,b,c])))
const four=process.argv.includes('--four')
const paths=four?triples.flatMap(p=>directions.map(last=>[...p,last])):[[],...triples,...[1,4,8].flatMap(n=>directions.map(d=>Array(n).fill(d))),
    [66,67,66,67,66,67,66,67,66,67],[68,65,67,66,65,68,66,67,68,65]]
for(const braid of [false,true]){
console.log(braid?"braid":"skew")
const extensions=[0,0,0,0]
let newPairs=0,oldExtra=0,newExtra=0,count=0,faults=0,opened=0,checked=0,collections=0,oldMax=0,newMax=0
for(const reverse of [false,true]){
    const name=reverse?'reverse':'forward'
    const s=braid?source(reverse).replace('((x : 65) : x),((z : 65) : z)','((x : 65) : z),((z : 65) : x)'):source(reverse)
    if(braid)assert.notEqual(s,source(reverse))
    const old=build(prior,s,'old '+name)
    const site=extensionSite(old)
    const now=build(current,s,'new '+name)
    if(!braid&&!reverse){
        const x=checkOrder(old,site),y=checkOrder(now,index('Shared,New'))
        assert.deepEqual(x.map(k=>k.trace),y.map(k=>k.trace))
        console.log('prior',JSON.stringify(x))
        console.log('current',JSON.stringify(y))
    }
    for(const [mode,a,b] of [['normal',old,now],['4K',frequentScans(old),frequentScans(now)]]){
        if(four&&mode==='normal')continue
        const boot=b.readUInt32LE(24)-b.readUInt32LE(b.readUInt32LE(32)+16)
        const tag=b.readUInt32LE(boot-136)
        for(const path of paths)for(const i of [66,67])for(const m of (four?[0,5,6]:path.length===3?[5]:[0,1,2,3,4,5,6])){
            const id=[name,mode,path.join('-'),i,m].join('/')
            const input=[m,i,...path,0,...Array(four?35:path.length>=8?257:0).fill(81)]
            // Mismatch skips both gates and both outer success paths.
            // After the innermost equality returns, the middle reader
            // must finish its own head turns first. Only then can the
            // outer reader finish its head turns. Tail turns have no
            // suspended After operation. 6 introduces a late mismatch.
            const next=path.some(d=>d===65||d===67)?73:path.includes(66)?74:-1
            const marker=m===2?83:i!==66?-1:m===1?(reverse?82:76):m===3?87:m===4?89:m===5?next:-1
            const output=marker>=0?'':i===66&&(m!==6||next===-1)?'Y':'N'
            const before=[],after=[]
            const visits=new Uint32Array(a.length/4)
            const r=run(a,input,30_000_000,undefined,visits,before)
            const hits=new Uint32Array(b.length/4)
            const q=run(b,input,30_000_000,({status,peek,heapBase,frontier,returned})=>{
                if(status)return
                for(let p=heapBase;p<frontier;p+=32){
                    if(returned.has(p)||peek(p)!==tag)continue
                    checkPair(peek,p,tag,heapBase,frontier,returned,id)
                    for(const k of [8,16]){
                        const child=childAt(peek,p,k)
                        assert.ok(child>0&&child%8===0&&child<frontier&&!returned.has(child),id)
                    }
                    checked++
                }
            },hits,after)
            if(!q.status)assert.equal(hits[index('Shared,New')],hits[index('Back,Pop')]+hits[index('Back,TailRef')],id)
            assert.equal(visits[site],hits[index('Shared,New')],id)
            oldExtra+=visits[site]
            newExtra+=hits[index('Shared,New')]
            newPairs+=hits[index('Shared,New')]-hits[index('Shared,Word')]
            for(const result of [r,q]){
                assert.equal(result.status,+(marker>=0),id)
                assert.equal(result.marker,marker,id)
                assert.equal(result.output.toString(),output,id)
            }
            assert.ok(before.length>0,id)
            assert.deepEqual(after,before,id)
            for(const k of ['allocated','heapPeak','collections'])assert.equal(r[k],q[k],id+'/'+k)
            count++;faults+=q.status;opened+=before.length;collections+=q.collections
            oldMax=Math.max(oldMax,r.stack);newMax=Math.max(newMax,q.stack)
            if(m===5&&i===66&&path.length===3&&path.every(d=>d===path[0])&&!reverse&&mode==='normal')
                console.log('resume',id,q.status,q.marker,q.output.toString()||'-',r.allocated,q.allocated,r.stack,q.stack,before.length)
            if(!m&&i===66&&path.length===8)extensions[path[0]-65]+=visits[site]
            if(!m&&i===66&&path.length>=8&&!reverse&&mode==='normal')
                console.log(id,r.steps,q.steps,r.allocated,q.allocated,r.heapPeak,q.heapPeak,r.stack,q.stack,a.length,b.length,visits[site],hits[index('Shared,New')])
        }
    }
}
assert.ok(count&&faults&&opened&&checked&&collections>count)
assert.equal(count,four?3072:1352)
// Count the fallback entries independently in both images. The totals
// below are for the shared kernel on each path distribution.
assert.equal(oldExtra,four?(braid?5916:4974):(braid?28144:20628))
assert.equal(newExtra,oldExtra)
console.log('PASS',{count,oldExtra,newExtra,newPairs,extensions,faults,opened,checked,collections,oldMax,newMax})
}

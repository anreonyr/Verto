import {checkPair,childAt} from './Pairs.mjs'
import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

// Complete is suspended in Q.tail with the links above L.head and
// possibly L.tail still present. The outer readers hold X -> Q -> L
// and P. The third reader wants X -> P. Read only the original children.
function program(flip,root){
    const a='p', b='(94 : (Wait (xs,i,m,~) : End m))'
    return `
Main (m,i : xs) => Pair ((66 : 84),xs,i,m)
Pair (x,xs,i,m) => Build (x,(94 : x),xs,i,m)
Build (x,p,xs,i,m) => With (p,((x : Probe (p,xs,i,m)) : p))
With (p,l) => Outer ((l,(((Start (p,l) : 84) : 77) : p)),~,~)
Start (p,l) => Second ((p,(CheckNow l : (66 : 84))),~,~)
CheckNow l => Alias ${root?'l':'(l : 82)'}
Alias w => Check ((w,w),~,~)
Check
    @(x,x) => 94
    _ => 95
Second
    @(x,x) => 66
    _ => 67
Probe (p,xs,i,m) => Third ((${flip?b+','+a:a+','+b}),~,~)
Wait
    (~,_,2,_) => Fault (~,(83))
    (~,i,_,buf) => Pick (buf,i)
    ((x : xs),i,m,buf) => Wait (xs,i,m,(x : buf))
Pick
    (~,i) => i
    ((_ : xs),i) => Pick (xs,i)
End
    1 => Fault (~,(84))
    _ => 84
Third
    @(x,x) => 77
    _ => 78
Fault (0,_) => 90
Outer
    @(x,x) => (89)
    _ => (78)
`
}
let checks=0,faults=0,opens=0,scans=0,checked=0
for(const flip of [false,true])for(const root of [false,true]){
    const name=[flip?'right':'left',root?'root':'below'].join('/')
    const src=program(flip,root)
    const x=build(prior,src,'v14 '+name),y=build(current,src,'v15 '+name)
    for(const [mode,a,b] of [['normal',x,y],['4K',frequentScans(x),frequentScans(y)]]){
        const boot=b.readUInt32LE(24)-b.readUInt32LE(b.readUInt32LE(32)+16)
        const tag=b.readUInt32LE(boot-136)
        for(const n of [0,1,257])for(const i of [66,67])for(const m of [0,1,2]){
            const id=[name,mode,n,i,m].join('/'),input=[m,i,...Array(n).fill(71)]
            const before=[],after=[]
            const p=run(a,input,1000000,undefined,undefined,before)
            const q=run(b,input,1000000,({status,peek,heapBase,frontier,returned})=>{
                if(status)return
                for(let v=heapBase;v<frontier;v+=32){
                    if(returned.has(v)||peek(v)!==tag)continue
                    checkPair(peek,v,tag,heapBase,frontier,returned,id)
                    for(const offset of [8,16]){
                        const c=childAt(peek,v,offset)
                        assert.ok(c>0&&c%8===0&&c<frontier&&!returned.has(c),id)
                    }
                    checked++
                }
            },undefined,after)
            const marker=m===2?83:m===1&&i===66?84:-1
            for(const r of [p,q]){
                assert.equal(r.status,+(marker>=0),id)
                assert.equal(r.marker,marker,id)
                assert.equal(r.output.toString(),marker>=0?'':i===66?'Y':'N',id)
            }
            assert.deepEqual(before,after,id)
            checks++;faults+=q.status;scans+=q.collections;opens+=after.length
            if(!m&&i===66&&n===257)console.log(id,p.steps,q.steps,q.allocated,q.heapPeak,q.stack,b.length,q.collections)
        }
    }
}
assert.ok(checks&&faults&&opens&&scans>checks&&checked)
console.log('PASS',{checks,faults,opens,scans,checked})

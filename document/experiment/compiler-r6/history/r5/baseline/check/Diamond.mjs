import {checkPair,childAt} from './Pairs.mjs'
import {program} from './DiamondInput.mjs'
import {checkControl,extensionSite} from './Prior.mjs'
let opened=0,controls=0,detours=0,avoided=0
import {index} from './Locations.mjs'
import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

let count=0,failures=0,scans=0,checked=0
for(const reverse of [false,true])for(const match of [false,true]){
    const name=[reverse?'right':'left',match?'accept':'reject'].join('/')
    const old=build(prior,program(reverse,match),'v14 '+name),site=extensionSite(old)
    const guest=build(current,program(reverse,match),'diamond '+name)
    const boot=guest.readUInt32LE(24)-guest.readUInt32LE(guest.readUInt32LE(32)+16)
    const tag=guest.readUInt32LE(boot-136)
    for(const [mode,m] of [['normal',guest],['4K',frequentScans(guest)]]){
        const baseline=mode==='normal'?old:frequentScans(old)
        for(const n of [0,1,2,3,4,7,8,11,12,13,14])for(const i of [66,67])for(const k of [0,1]){
            const id=[name,mode,n,i,k].join('/')
            const input=[k,i,...Array(n).fill(65)]
            // Equal bases reach the inner left gate. Unequal bases
            // skip both gates. Only the accept variant then matches
            // the waiting base, exposing the first outer tail (90).
            const catches=i===67&&match
            const marker=i===66&&k?(reverse?82:76):catches&&n?90:-1
            const output=marker>=0?'':catches?'Y':'N'
            const visits=new Uint32Array(m.length/4)
            const a=[],b=[]
            const r=run(m,input,20_000_000,({status,peek,heapBase,frontier,returned})=>{
                if(status)return
                for(let p=heapBase;p<frontier;p+=32){
                    if(returned.has(p)||peek(p)!==tag)continue
                    checkPair(peek,p,tag,heapBase,frontier,returned,id)
                    for(const off of [8,16]){
                        const c=childAt(peek,p,off)
                        assert.ok(c%8===0&&c<frontier&&!returned.has(c),id)
                    }
                    checked++
                }
            },visits,a)
            const hits=new Uint32Array(baseline.length/4)
            const ref=run(baseline,input,50_000_000,undefined,hits,b)
            checkControl(r,ref,a,b,id)
            opened+=a.length;controls++
            detours+=visits[index('Hit,Here')]
            avoided+=hits[site]-visits[index('Shared,New')]
            if(i===66&&!k&&n===14)console.log('v14',id,ref.steps,ref.allocated,ref.heapPeak,ref.stack,baseline.length,ref.collections,hits[site])
            assert.equal(visits[index('Shared,New')],0,id)
            if(n>=2)assert.ok(visits[index('Hit,Here')]>0,id)
            if(!r.status)assert.equal(visits[index('Hit,Here')],visits[index('Back,Mark')],id)
            assert.equal(r.status,+(marker>=0),id)
            assert.equal(r.marker,marker,id)
            assert.equal(r.output.toString(),output,id)
            if(i===66&&!k&&(n===2||n===14))console.log('v15',id,r.steps,r.allocated,r.heapPeak,r.stack,m.length,r.collections)
            count++;failures+=r.status;scans+=r.collections
        }
    }
}
assert.ok(scans>count&&checked>0&&failures>0)
assert.ok(controls===count&&detours&&opened)
console.log({controls,opened,detours,avoided})
console.log('PASS',{count,failures,scans,checked})

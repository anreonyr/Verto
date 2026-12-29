import {checkPair,childAt} from './Pairs.mjs'
import {checkControl,extensionSite} from './Prior.mjs'
let opened=0,controls=0,detours=0,avoided=0
import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'
import {index} from './Locations.mjs'

import {program} from './Examples.mjs'

let count=0,faults=0,extra=0,returns=0,scans=0,reuse=0,checked=0
for(const both of [false,true])for(const flip of [false,true]){
    const name=[both?'twins':'step',flip?'reverse':'forward'].join('/')
    const old=build(prior,program(both,flip),'v14 '+name),site=extensionSite(old)
    const elf=build(current,program(both,flip),name)
    for(const [mode,g] of [['normal',elf],['4K',frequentScans(elf)]]){
        const boot=g.readUInt32LE(24)-g.readUInt32LE(g.readUInt32LE(32)+16)
        const tag=g.readUInt32LE(boot-136)
        const baseline=mode==='normal'?old:frequentScans(old)
        for(const n of [0,1,2,3,4,7,10,12])for(const i of [66,67])for(const m of both?[0,1]:[0,1,2]){
            const id=[name,mode,n,i,m].join('/')
            const input=[m,i,...Array(n).fill(65)]
            if(!both)input.push(0,...Array(n>=3?257:0).fill(71))
            const visits=new Uint32Array(g.length/4)
            const a=[],b=[]
            const r=run(g,input,50_000_000,({status,peek,heapBase,frontier,returned})=>{
                if(status)return
                for(let p=heapBase;p<frontier;p+=32){
                    if(returned.has(p)||peek(p)!==tag)continue
                    checkPair(peek,p,tag,heapBase,frontier,returned,id)
                    for(const off of [8,16]){
                        const child=childAt(peek,p,off)
                        assert.ok(child%8===0&&child<frontier&&!returned.has(child),id)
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
            if(i===66&&!m&&[3,10,12].includes(n))console.log('v14',id,ref.steps,ref.allocated,ref.heapPeak,ref.stack,baseline.length,ref.collections,hits[site])
            if(both&&!flip&&mode==='normal'&&i===66&&!m&&n>=7){
                const total=(start,end)=>visits.subarray(index(start),end).reduce((a,b)=>a+b,0)
                assert.equal(visits.reduce((a,b)=>a+b,0),r.steps)
                const boundary=total('Bound',index('Shared,Next'))
                const locate=total('Twins',index('Twins,End')+1)
                const recover=total('Back,Next',index('Back,Right'))
                console.log('profile',id,'steps',r.steps,'boundary',boundary,'locate',locate,'recover',recover,
                    'checks',visits[index('Twins,Check')],'entered',visits[index('Twins')],'bound',visits[index('Bound')])
            }
            const marker=m===2?83:m===1&&i===66?(flip?82:76):-1
            assert.equal(r.status,+(marker>=0),id)
            assert.equal(r.marker,marker,id)
            assert.equal(r.output.toString(),r.status?'':'N',id)
            const pushed=visits[index('Shared,New')],removed=visits[index('Back,Pop')]+visits[index('Back,TailRef')]
            assert.equal(pushed,0,id)
            if(!r.status)assert.equal(pushed,removed,id)
            extra+=pushed;returns+=removed;count++;faults+=r.status;scans+=r.collections;reuse+=r.reusedSlots
            if(i===66&&!m&&[3,10,12].includes(n))console.log('v15',id,r.steps,r.allocated,r.heapPeak,r.stack,g.length,r.collections,pushed,removed)
        }
    }
}
assert.ok(checked&&faults&&scans>count&&reuse&&extra===returns)
assert.ok(controls===count&&detours&&avoided===0&&opened)
console.log({controls,opened,detours,avoided})
console.log('PASS',{count,faults,scans,reuse,extra,returns,checked})

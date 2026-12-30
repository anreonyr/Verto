import {checkPair,childAt} from './Pairs.mjs'
import assert from 'node:assert/strict'
import {checkControl, extensionSite} from './Prior.mjs'
import {prior, current, build, run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'
import {index} from './Locations.mjs'

// The first reader descends through one child of each fork. The next one
// reaches the same node through a private pair in the other child. The innermost
// reader encounters all the old marks in reverse operand order. Suspend
// and collect with all three comparisons still pending.
function program(mirror,tail) {
    const pair=(a,b)=>mirror?[b,a].join(','):[a,b].join(',')
    return `
Main (m,i : input) => Split (input,~,m,i)
Split
    ((0 : fuel),xs,m,i) => Build (xs,(66 : 84),~,m,i,fuel)
    ((x : input),xs,m,i) => Split (input,(x : xs),m,i)
Build
    (~,x,ds,m,i,fuel) => Same ((x,Waiting (${tail?'x,':''}ds,Probe (x,ds,m,i,fuel))),~,~)
    ((d : xs),x,ds,m,i,fuel) => Next (xs,x,(x : d),(d : ds),m,i,fuel)
Next (xs,x,w,ds,m,i,fuel) => Build (xs,${tail?'((94 : x) : w)':'(w : (94 : x))'},ds,m,i,fuel)
Waiting
${tail?`    (_,~,y) => y
    ((q : (x : _)),(d : ds),y) => (q : (Waiting (x,ds,y) : d))`:
`    (~,x) => x
    ((d : ds),x) => ((Waiting (ds,x) : d) : Fault (~,(90)))`}
Probe (x,ds,m,i,fuel) => Echo ((${pair('(x : Gate (m,76))','(Zed (x,ds,Third (x,ds,i,m,fuel)) : Gate (m,82))')}),~,~)
Zed
    (_,~,i) => (i : 84)
    ${tail?'(((_ : x) : w),(_ : ds),i) => ((94 : Zed (x,ds,i)) : w)':
           '((w : (_ : x)),(_ : ds),i) => (w : (94 : Zed (x,ds,i)))'}
Third (x,ds,i,m,fuel) => Last ((${pair('(Zed (x,ds,Wait (fuel,i,m,~)) : Gate (m,87))','(x : Gate (m,88))')}),~,~)
Last
    @(x,x) => 66
    _ => 67
Wait
    (~,_,2,_) => Fault (~,(83))
    (~,i,_,buf) => Pick (buf,i)
    ((x : xs),i,m,buf) => Wait (xs,i,m,(x : buf))
Pick
    (~,i) => i
    ((_ : xs),i) => Pick (xs,i)
Gate
    (1,n) => Fault (~,(n))
    _ => 88
Echo
    @(x,x) => 69
    _ => 70
Fault (0,_) => 90
Same
    @(x,x) => (89)
    _ => (78)
`
}
let oldExtra=0,observed=0,cases=0,failures=0,stops=0,opened=0,closed=0,extra=0,scans=0,checked=0
for(const tail of [false,true])for(const mirror of [false,true]){
    const name=(tail?'tail':'head')+'/'+(mirror?'mirror':'forward')
    const src=program(mirror,tail)
    const old=build(prior,src,'v14 '+name),site=extensionSite(old)
    const elf=build(current,src,'v15 '+name)
    for(const [mode,h,g] of [['normal',old,elf],['4K',frequentScans(old),frequentScans(elf)]]){
        const boot=g.readUInt32LE(24)-g.readUInt32LE(g.readUInt32LE(32)+16)
        const tag=g.readUInt32LE(boot-136)
        for(const n of [0,1,2,4,8,12])for(const i of [66,67])for(const m of [0,1,2]){
            const id=[name,mode,n,i,m].join('/')
            const input=[m,i,...Array(n).fill(65),0,...Array(257).fill(81)]
            const before=[],after=[],hits=new Uint32Array(h.length/4)
            const control=run(h,input,50_000_000,undefined,hits,before)
            const visits=new Uint32Array(g.length/4)
            const r=run(g,input,50_000_000,({status,peek,heapBase,frontier,returned})=>{
                if(status)return
                for(let p=heapBase;p<frontier;p+=32) {
                    if(returned.has(p)||peek(p)!==tag)continue
                    checkPair(peek,p,tag,heapBase,frontier,returned,id)
                    for(const off of [8,16]) {
                        const child=childAt(peek,p,off)
                        assert.ok(child>0&&child%8===0&&child<frontier&&!returned.has(child),id)
                    }
                    checked++
                }
            },visits,after)
            checkControl(control,r,before,after,id)
            oldExtra+=hits[site];observed+=before.length
            const marker=m===2?83:m===1&&i===66?(mirror?88:87):-1
            assert.equal(r.status,+(marker>=0),id)
            assert.equal(r.marker,marker,id)
            assert.equal(r.output.toString(),r.status?'':'N',id)
            const entered=visits[index('Hit,Here')], left=visits[index('Back,Fork')]
            const blocked=visits[index('Hit,End')],pushed=visits[index('Shared,New')]
            assert.equal(entered,2*Math.max(n-1,0),id)
            assert.equal(blocked*2,entered,id)
            assert.equal(pushed,0,id)
            if(i===66&&!m&&n===12){
                console.log('v14',id,control.steps,control.allocated,control.heapPeak,control.stack,h.length,control.collections,hits[site])
                console.log('v15',id,r.steps,r.allocated,r.heapPeak,r.stack,g.length,r.collections,pushed)
            }
            if(!r.status){
                assert.equal(left,entered,id)
                assert.equal(visits[index('Twins,Load')-2],tail?0:left,id)
                assert.equal(visits[index('Back,Mark')],entered,id)
                assert.equal(pushed,visits[index('Back,Pop')]+visits[index('Back,TailRef')],id)
            }
            cases++;failures+=r.status;opened+=entered;closed+=left;extra+=pushed;scans+=r.collections;stops+=blocked
        }
    }
}
assert.ok(!oldExtra&&observed&&checked&&failures&&scans>cases&&!extra&&opened&&closed&&stops)
console.log('PASS',{cases,failures,opened,closed,oldExtra,extra,scans,stops,checked,observed})

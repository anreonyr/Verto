import {checkPair,childAt} from './Pairs.mjs'
import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

// Change the number of outstanding comparisons without changing either
// the compiler or the depth of the shared tree. A zero separates the
// reader list from the tree description. The outer reader owns p. Each
// Probe enters p through its own pair, sometimes from the opposite side.
// Its next demand opens another Probe before this one can return.
const source=`
Main (m, i : stream) => Split (stream, ~, m, i)
Split
    ((0 : xs), ds, m, i) => Outer (Build (xs, 66), xs, ds, m, i)
    ((d : stream), ds, m, i) => Split (stream, (d : ds), m, i)
Outer (p, xs, ds, m, i) => Check (((p : Gate (m, 97)), (Build (xs, Probe (p, xs, ds, m, i)) : Gate (m, 98))), p, ~)
Probe
    (_, _, ~, _, i) => i
    (p, xs, (34 : ds), m, i) => Echo ((((Hold 93 : Build (xs, Probe (p, xs, ds, m, i))) : Gate (m, 34)), ((Hold 93 : p) : Gate (m, 96))), ~, ~)
    (p, xs, (d : ds), m, i) => Echo (((p : Gate (m, d)), (Build (xs, Probe (p, xs, ds, m, i)) : Gate (m, 96))), ~, ~)
Echo
    @(x, x) => 66
    _ => 67
Gate
    (1, n) => Fault (~, (n))
    (2, 96) => Fault (~, (96))
    (3, 97) => Fault (~, (97))
    _ => 99
Fault (0, _) => 90
Check
    row :: @(x,x) => Yes row
    row => No row
Yes (_, p, _) => Flat (89, p, p)
No (_, p, _) => Flat (78, p, p)
Flat #xs => xs
Build
    (~, p) => p
    ((1 : xs), p) => Build (xs, (Hold 1 : p))
    ((2 : xs), p) => Build (xs, (p : p))
    ((x : xs), p) => Build (xs, (p : Hold x))
Hold x => (x,x)
`
// Compute the leaves from the input, without consulting either guest.
// The selector 2 aliases both fields to one existing subtree.
function leaves(xs) {
    let p=[66]
    for (const x of xs) p=x===1?[1,1,...p]:x===2?[...p,...p]:[...p,x,x]
    return p
}
const forms=[
    ['control',[]],
    ['head',[6,7,8,9,10,11,12,13]],
    ['tail',[1,1,1,1,1,1,1,1]],
    ['alias',[1,2,96,2,1,5]]
]
for(const [version,c] of [['v14',prior],['v15',current]]) {
    const g=build(c,source,version+' joins')
    let count=0,faults=0,scans=0,reused=0,pairs=0
    for(const [mode,elf] of [['normal',g],['4K',frequentScans(g)]]) {
        const boot=elf.readUInt32LE(24)-elf.readUInt32LE(elf.readUInt32LE(32)+16)
        const empty=elf.readUInt32LE(boot-160),tag=elf.readUInt32LE(boot-136)
        for(const [shape,xs] of forms) {
            const p=leaves(xs)
            function check(d,i,m,report=false) {
                const ds=Array.from({length:d},(_,j)=>33+((j+d)%2))
                // Split reverses the list. The first supplied reader is
                // the last to enter, hence its gate is first on return.
                // The innermost mismatch suppresses all later faults.
                const marker=i!==66?-1:m===1?(ds[0]??97):m===2&&d?96:m===3?97:-1
                const out=marker<0?[i===66?89:78,...p,...p]:[]
                const id=[version,mode,shape,d,i,m].join('/')
                const r=run(elf,[m,i,...ds,0,...xs],150_000_000,({status,peek,heapBase,frontier,returned})=>{
                    if(status)return
                    assert.equal(peek(empty+16),empty,id)
                    assert.equal(peek(empty+20),0,id)
                    for(let a=heapBase;a<frontier;a+=32) {
                        if(returned.has(a)||peek(a)!==tag)continue
                        checkPair(peek,a,tag,heapBase,frontier,returned,id,version)
                        for(const off of [8,16]){
                            const child=childAt(peek,a,off,version)
                            assert.ok(child>=empty&&child<frontier&&child%8===0,id)
                            assert.ok(!returned.has(child),id)
                        }
                        pairs++
                    }
                })
                assert.equal(r.status,+(marker>=0),id)
                assert.equal(r.marker,marker,id)
                assert.deepEqual(r.output,Buffer.from(out),id)
                count++; faults+=+(marker>=0); scans+=r.collections; reused+=r.reusedSlots
                if(report) console.log(version,mode,shape,d,r.steps,r.allocated,r.heapPeak,r.stack,g.length,r.collections)
            }
            for(const d of [0,1,2,3,7,16,32])for(const i of [66,67])for(const m of [0,1,2,3])
                check(d,i,m,i===66&&m===0&&[1,16,32].includes(d))
            for(const d of mode==='normal'?[64,128,256,512,1024]:[64,128])check(d,66,0,true)
            check(64,67,1)
            check(64,66,2)
        }
    }
    assert.equal(count,492)
    assert.ok(scans>count&&reused>0&&pairs>1000)
    console.log('PASS',version,{count,faults,scans,reused,pairs})
}

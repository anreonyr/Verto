import {checkPair,childAt} from './Pairs.mjs'
import assert from 'node:assert/strict'
import {current,run,read,build} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

// After a successful program, look directly at guest memory. Each pair
// must have a valid header and two live child references. Ignore free slots.
let checked=0, cases=0
function verify(elf,xs,want){
    const boot=elf.readUInt32LE(24)-elf.readUInt32LE(elf.readUInt32LE(32)+16)
    const empty=elf.readUInt32LE(boot-160),tag=elf.readUInt32LE(boot-136)
    const atoms=elf.readUInt32LE(boot-112)
    assert.equal(empty,0x2000040)
    assert.equal(atoms,0x3000000)
    assert.ok(tag>=elf.readUInt32LE(24)&&tag<elf.readUInt32LE(24)+4096)
    const r=run(elf,xs,200_000_000,({status,peek,heapBase,frontier,returned})=>{
        assert.equal(status,0)
        assert.equal(peek(empty+16),empty)
        assert.equal(peek(empty+20),0)
        const inspect=p=>{
            if(peek(p)!==tag)return
            checkPair(peek,p,tag,heapBase,frontier,returned,'header at '+p)
            for (const off of [8,16]) {
                const ptr=childAt(peek,p,off)
                assert.ok(ptr>=empty&&ptr<frontier&&ptr%8===0,'child at '+(p+off))
                assert.ok(!returned.has(ptr),'released child at '+(p+off))
            }
            checked++
        }
        for(let p=heapBase;p<frontier;p+=32)if(!returned.has(p))inspect(p)
        for(let i=0;i<256;i++)inspect(atoms+i*256+32)
    })
    assert.deepEqual(r.output,Buffer.from(want))
    cases++
}
const input=JSON.parse(read('Depth.json'))
const tests=input.filter(([k])=>k==='Spine'||k==='Weave')
tests.push(['Alias',`
Main xs => Check ((Build (xs, (65)), Build (xs, (66))), xs, ~)
Check
    @(x, x) => (89)
    _ => (78)
Build
    (~,p) => p
    ((x : xs),p) => Build (xs, (p : Hold x))
Hold x => x
`])
tests.push(['Equal',tests.at(-1)[1].replace('(66)','(65)')])
for(const [name,src] of tests){
    const g=build(current,src,name)
    for(const elf of [g,frequentScans(g)])
        for(const n of [1,128,513,1025]){
            const want={Spine:'Q'.repeat(n)+'AB',Weave:'ABBA',Alias:'N',Equal:'Y'}[name]
            verify(elf,Buffer.alloc(n,81),want)
        }
}
assert.ok(checked>1000)
console.log('PASS',cases,'executions,',checked,'pair checks')

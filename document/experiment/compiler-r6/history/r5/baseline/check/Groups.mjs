import assert from 'node:assert/strict'
import {prior,current,build,run} from './Offline.mjs'
import {sites} from './Positions.mjs'

// Four separately allocated pairs come from four equal input octets.
// No delay and no allocation intervenes between these comparisons.
const program=`
Main (p,q,r,s) => Four ((p : 84),(q : 84),(r : 84),(s : 84))
Four (a,b,c,d) => Judge (((a : (c : (a : (b : 73)))),(b : (d : (c : (d : 73))))),~,~)
Judge
    @(x,x) => (89)
    _ => (78)
`
function test(compiler,version){
    const g=build(compiler,program,version)
    const base=g.readUInt32LE(80)
    const [begin,,,fork]=sites(g)
    const word=i=>g.readUInt32LE(i*4)
    const regs=[begin,begin+2].map(i=>word(i)>>>15&31)
    // Bne Scratch, AtomTag, Same in the common comparison prefix.
    const w=word(begin+7)
    assert.equal(w&0x707f,0x1063)
    const same=base+(begin+7)*4+((w>>31<<12)|(w<<4&2048)|(w>>>20&2016)|(w>>>7&30))
    const pairs=[],answers=[]
    let count=0,start=0
    function observe(n,pc,lo,hi,reads,out,pages){
        if(start&&(pc===same||pc===base+begin*4)){
            answers.push({path:pc===same?'hit':'descend',steps:n-start})
            start=0
        }
        if(pc!==base+fork*4||++count%2)return
        const pos=regs.map(i=>lo[i]+hi[i]*2**32)
        const read=p=>pages[Math.floor(p/1048576)][(p&1048575)>>>2]
        const name=p=>read(p+4)/2
        const names=pos.map(name)
        if(pairs.length===3){
            const [[a,b],[c,d]]=pairs.map(k=>k.pos)
            const state=[a,b,c,d].map(name)
            assert.deepEqual(state,[1,1,1,2])
            console.log(version,'after a=c',state)
        }
        pairs.push({pos,names})
        start=n
    }
    const delays=[]
    const r=run(g,[66,66,66,66],1000000,undefined,undefined,delays,observe)
    assert.equal(r.status,0)
    assert.equal(r.output.toString(),'Y')
    const [[a,b],[c,d]]=pairs.map(k=>k.pos)
    assert.equal(new Set([a,b,c,d]).size,4)
    assert.deepEqual(pairs.map(k=>k.pos),[[a,b],[c,d],[a,c],[b,d]])
    assert.equal(answers.length,4)
    for(let i=0;i<4;i++)console.log(version,['a=b','c=d','a=c','b=d'][i],pairs[i],answers[i])
    console.log(version,r.steps,r.allocated,r.heapPeak,r.stack,g.length,delays)
    return {delays,paths:answers.map(x=>x.path),names:pairs.map(x=>x.names)}
}
const old=test(prior,'v14'),now=test(current,'v15')
assert.deepEqual(old.delays,[])
assert.deepEqual(now.delays,old.delays)
assert.deepEqual(old.paths,now.paths)
assert.deepEqual(old.names,now.names)
assert.deepEqual(now.paths,['descend','descend','descend','descend'])
assert.deepEqual(now.names,[[0,0],[0,0],[1,2],[1,2]])
console.log('PASS')

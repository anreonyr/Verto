import assert from 'node:assert/strict'
import {read,source,current,run,hash,prior} from './Offline.mjs'

const fixture=JSON.parse(read('Inputs.json'))
const core=fixture['Rewrite.vt']
assert.equal(core.split('\n').filter(l=>l.trim()&&!l.startsWith('//')).length,21)
assert.equal(hash(core),'b9f940eb35a24c8d3fcfd479edda42654886f4e311c75db421f48c7b67a62666')
assert.equal(source.split(core).length,2)
const report={source:hash(source),size:Buffer.byteLength(source),core:hash(core),seed:hash(prior),image:hash(current),generations:[],controls:[]}
function compile(compiler,src,rows) {
    const {output,...record}=run(compiler,src)
    assert.equal(record.status,0)
    assert.equal(output.readUInt32LE(),0x464c457f)
    assert.equal(output.readUInt32LE(96),output.length)
    rows.push({...record,size:output.length,hash:hash(output)})
    return output
}
let m=prior
const program=JSON.parse(read('Depth.json')).find(([name])=>name==='Spine')[1]
const sample=fixture['Verto-Functional-Direct.vt']
const inputs=['0','1','11','100','2147483647','65536','-1','abc','']
function observe(g,x) {
    const {output,status,marker}=run(g,x)
    return {status,marker,output:output.toString('hex')}
}
let control
for(let i=0;i<=3;i++) {
    if (i) m=compile(m,source,report.generations)
    const results={stage:i,functional:[],spine:[]}
    const spine=compile(m,program,results.spine)
    for (const n of [0,1,8192,65536]) {
        const {output,...r}=run(spine,Buffer.alloc(n,81))
        assert.equal(r.status,0)
        assert.equal(output.toString(),'Q'.repeat(n)+'AB')
        results.spine.push({depth:n,...r,output:output.length})
    }
    const g=compile(m,sample,results.functional)
    const outputs=inputs.map(x=>observe(g,x))
    if (i) assert.deepEqual(outputs,control)
    else control=outputs
    results.functional.push({inputs,outputs})
    results.image=hash(m)
    report.controls.push(results)
}
report.thirdMatchesDistribution=m.equals(current)
report.secondMatchesThird=report.generations[1].hash===report.generations[2].hash
console.log(JSON.stringify(report,null,2))

import assert from 'node:assert/strict'
import {prior,current,run,build} from './Offline.mjs'

// Enumerate every ordered binary tree with at most three internal nodes.
// Each leaf can be empty or a different atom. Generate expectations while
// constructing the tree, independently of Verto's projection rules.
const shape=[['~','@']]
for (let n=1;n<=3;n++) {
    const trees=[]
    for(let i=0;i<n;i++)
        for(const l of shape[i])for(const r of shape[n-i-1])trees.push('('+l+' : '+r+')')
    shape.push(trees)
}
const expected=[]
let program='\nMain\n'
for(const [i,tree] of shape.flat().entries()) {
    const leaves=[]
    const expr=tree.replaceAll('@',()=>{const x=(i*67+leaves.length*103)&255;leaves.push(x);return String(x)})
    expected.push(Buffer.from(leaves))
    const application='Flat '+expr
    program+='    ('+i+') => '+(leaves.length===1?'('+application+')':application)+'\n'
}
program+='Flat #xs => xs\n'
assert.equal(expected.length,102)
for (const [name,m] of [['v14',prior],['v15',current]]) {
    const guest=build(m,program,name+' shapes')
    expected.forEach((bytes,i)=>{
        const r=run(guest,[i])
        assert.equal(r.status,0,name+' '+i)
        assert.deepEqual(r.output,bytes,name+' '+i)
    })
    console.log('PASS',name,expected.length)
}

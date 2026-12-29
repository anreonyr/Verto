import {current,prior,run,read} from './Offline.mjs'
const check=(run,compiler,tests)=>{
 const result=[],seq=[0,255,128,65,34,10,13,99,1,2,20,88,5]
 for(let [name,s,ns] of tests){
    let g=run(compiler,s)
    if(g.status)throw Error('compile '+name)
    for(let n of ns){
        let input=Uint8Array.from({length:n},(_,i)=>name==='History'?seq[i%seq.length]:81)
        let r=run(g.output,input)
        let h=n%2?'BAAB':'ABBA',o={Forward:'ABBA',Rotate:h,Project:h+(n%2?'BA':'AB'),Reject:null,Ignore:'OK',History:h+Array.from(input,c=>String.fromCharCode(c)).reverse().join(''),Weave:'ABBA',FailingProjection:null,Spine:'Q'.repeat(n)+'AB',Retry:'Y'}[name]
        let good=r.status===(o===null?1:0)&&r.output.length===(o||'').length&&r.output.every((c,i)=>c===o.charCodeAt(i))
        result.push([name,n,good,r.status,r.steps,r.heap,r.stack,r.allocated,r.heapPeak,r.reusedSlots,r.collections,g.output.length])
        if(!good)throw Error('failed '+JSON.stringify(result.at(-1)))
    }
 }
 return result
}
const tests=JSON.parse(read('Depth.json').toString())
for(const [version,m] of [['v14',prior],['v15',current]]) {
    const rows=check(run,m,tests)
    for (const row of rows) console.log(version,...row)
    console.log('PASS',version,rows.length)
}

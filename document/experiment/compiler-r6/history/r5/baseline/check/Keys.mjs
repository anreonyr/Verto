import {current,source,run,read} from './Offline.mjs'
const check=(run,compiler,source,{first,add})=>{
const src=source.slice(0,source.lastIndexOf('\nMain\n'))+add
let {output:g,...build}=run(compiler,src)
if(build.status)throw Error('compile '+JSON.stringify(build))
let log=[],deep=[]
for(let i=0;i<132;i++){
 const r=run(g,[i],30000000),status=+(!!first[i]||[9,10,24,75,123,124].includes(i))
 if(r.status!==status||r.output.join()!==(status?'':'89')||first[i]&&r.marker!==first[i]||i===75&&r.marker===65)throw Error('probe '+i+' '+[r.status,r.output,r.marker])
 log.push([i,r.status,r.marker,r.output.length])
}
for(const prefix of [[255],[254,0],[254,1]])for(const bit of [0,1]){
 let a=[32,8192].map(n=>{let r=run(g,[...prefix,...Array(n).fill(bit)]);if(r.status||r.output.join()!=='89')throw Error('deep '+prefix);return r.stack})
 if(a[0]!==a[1])throw Error('stack '+prefix)
 deep.push([prefix,bit,a])
}
return {build,log,deep}
}
const result=check(run,current,source,JSON.parse(read("Keys.json").toString()))
console.log(JSON.stringify(result));console.log('PASS',result.log.length,'checks and depth comparisons',result.deep)

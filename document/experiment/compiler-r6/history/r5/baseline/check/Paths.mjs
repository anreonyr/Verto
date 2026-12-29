import {run,read,current,prior} from './Offline.mjs'
const core=JSON.parse(read('Inputs.json'))['Rewrite.vt']
const tree=(start,size)=>size===1?String(start):'('+tree(start,size/2)+' : '+tree(start+size/2,size/2)+')'
const input='\n'+core+`
Main xs => Connect ((Path xs), Tree ~)
Path
    ~ => ~
    (0 : more) => (~ : Path more)
    (1 : more) => ((~) : Path more)
Tree ~ => ${tree(0,256)}
`
const check=(run,compiler,source)=>{
 let g=run(compiler,source)
 if(g.status)throw Error('tree compile')
 let checks=0
 for(let i=0;i<256;i++){
    let p=Array.from({length:8},(_,k)=>(i>>>(7-k))&1)
    for(let n=0;n<2;n++){
       let r=run(g.output,n?[...p,i&1]:p)
       if(r.status||r.output.length!==1-n||!n&&r.output[0]!==i)throw Error([i,n,r.status,r.output.slice(0,4)])
       checks++
    }
 }
 return [checks,g.output.length]
}
for(const m of [prior,current])console.log(check(run,m,input))

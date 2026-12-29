import assert from 'node:assert/strict'
import {source} from './Offline.mjs'

// Derive the measurement sites from each physical word in this version.
export function layout(s){
const rows=[],labels=new Map()
 let pc=416
 function split(a){
    let i=a.indexOf('(');if(i<0)return a
    let parts=[a.slice(0,i).trim()],d=0,k=i+1
    for(i++;i<a.length;i++){
      if (a[i]===','&&!d || i===a.length-1){parts.push(split(a.slice(k,i).trim())); k=i+1}
      if(a[i]==='(')d++
      if(a[i]===')')d--
    }
    return parts
 }
 function emit([f,x,y,k],depth=0){
    if(f==='Label'){labels.set([x,y,k].filter(Boolean).join(','),pc);return}
    if(f==='PackRefs'){emit(['Slli',x,x,'30']);emit(['Add',x,x,y]);return}
    if(f==='SplitRefs'){emit(['Srli',x,y,'33']);emit(['Slli',x,x,'3']);emit(['Slli',y,y,'31']);emit(['Srli',y,y,'31']);return}
    let slot=depth
    if(Array.isArray(x)){emit([x[0],'$'+slot,...x.slice(1)],slot);x='$'+slot++}
    if(k!==undefined&&Array.isArray(y)){emit([y[0],'$'+slot,...y.slice(1)],slot);y='$'+slot}
    rows.push([f,x,y,k]);pc+=4
 }
 for(let line of s.slice(s.indexOf('Kernel ~ => ('),s.indexOf('// 6d   Image')).split('\n').slice(1)){
    let l=line.replace(/\/\/.*/,'').trim();if(!l||l===')')continue
    emit(l==='Ecall'?['Ecall']:split(l))
 }
 return {rows,labels,pc}
}
const {labels}=layout(source)
export function index(name) {
    const offset=labels.get('CompareTree,'+name)
    assert.ok(offset&&!(offset%4),name)
    return offset/4
}

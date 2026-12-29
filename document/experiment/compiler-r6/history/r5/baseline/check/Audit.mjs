import {layout} from './Locations.mjs'
import assert from 'node:assert/strict'
import {build,run,current,prior,source} from './Offline.mjs'

// Decode the final words independently. The source walk orders both
// arguments before their consumer and counts unfinished left operands.
const audit=(s,m)=>{
 const {rows,labels,pc:limit}=layout(s)
 const assign={},u=i=>new DataView(m.buffer,m.byteOffset,m.length).getUint32(i,true),assert=(v,w)=>{if(!v)throw Error(JSON.stringify(w))}
 let pc=limit
 const words=rows.length,end=pc
 const pos={Ld:[7,15],Lwu:[7,15],Addi:[7,15],Slli:[7,15],Srli:[7,15],Lui:[7],Add:[7,15,20],Sd:[20,15],Beq:[15,20],Bne:[15,20],Bltu:[15,20],Jal:[7],Jalr:[7,15],Ecall:[]}
 const ops={Ld:3,Lwu:3,Addi:19,Slli:19,Srli:19,Lui:55,Add:51,Sd:35,Beq:99,Bne:99,Bltu:99,Jal:111,Jalr:103,Ecall:115}
 let branches=0
 pc=416
 for(let row of rows){
    let [f,x,y,k]=row,v=u(pc)
    assert((v&127)===ops[f],[pc,v,row])
    for(let i=0;i<pos[f].length;i++){
        let r=row[i+1];if(Array.isArray(r))continue
        let actual=(v>>>pos[f][i])&31
        if(assign[r]==null)assign[r]=actual
        assert(assign[r]===actual,[r,actual,assign[r],pc,row])
    }
    if(ops[f]===111||ops[f]===99){
        const off=ops[f]===111?((v>>31)<<20 | v&0xff000 | v>>>9&2048 | v>>>20&2046):((v>>31)<<12 | v<<4&2048 | v>>>20&2016 | v>>>7&30)
        let dest=(ops[f]===111?y:k).slice(1).join(',')
        assert(pc+off===labels.get(dest),[pc,off,dest,labels.get(dest)]);branches++
    }
    pc+=4
 }
 // Offsets 32 and 40 in Empty have no comparison clients.
 const borrowed=rows.map(([op,x,y,k],i)=>[416+4*i,op,x,y,k])
     .filter(([pc,op,x,y,k])=>y==='Empty'&&['32','40'].includes(k))
 const expected=['Scan','Release,Back'].flatMap((key,j)=>['Caller','Return'].map((r,i)=>
    [labels.get(key)+4*i,j?'Ld':'Sd',r,'Empty',String(32+i*8)]))
 assert(JSON.stringify(borrowed)===JSON.stringify(expected),borrowed)
 const defs=[...s.slice(s.indexOf('Kernel ~ => ('),s.indexOf('// 6d   Image')).matchAll(/^    Label \((.*)\)$/gm)]
 assert(defs.length===labels.size,'duplicate runtime label')
 let regs=Object.values(assign)
 assert(new Set(regs).size===regs.length && !regs.includes(2),assign)
 for(let [r,n] of Object.entries({Zero:0,Result:10,Buffer:11,Count:12,System:17}))assert(assign[r]===n,r)
 // Only displaced edges and unfinished named comparisons may extend
 // the stack. No comparison may bump the heap frontier.
 const stackWrites=[]
 const grow=[labels.get('CompareTree,Shared,New')+32,labels.get('CompareTree,Shared,Word')]
 const shrink=['CompareTree,Back,Pop','CompareTree,Back,TailRef'].map(k=>labels.get(k))
 grow.push(labels.get('CompareTree,Mark,Root')-8,labels.get('CompareTree,Mark,Root')+4)
 shrink.push(labels.get('CompareTree,Mark,Back'),labels.get('CompareTree,Mark,End')+8)
 let checked=0
 for(const [start,stop] of [['CompareTree,Begin','NilTag'],['CompareTree,Same,Fork','GetSymbol'],['CompareTree','CompareForm'],['CompareTree,Twins,Tail','Complete,Root'],['CompareTree,Mark,Open','CompareTree,Mark,End']]){
    const a=labels.get(start),b=stop==='CompareTree,Mark,End'?limit:labels.get(stop)
    assert(a<b,[start,stop])
    for(let p=a;p<b;p+=4) {
        const v=u(p),op=v&127,d=v>>>7&31
        if(op!==35&&op!==99){
            assert(d!==assign.Heap,[p,d])
            if(d===assign.Stack){
                stackWrites.push(p)
                assert(op===19&&(v>>>15&31)===assign.Stack,[p,d])
                assert((v>>20)===(grow.includes(p)?8:-8),p)
            }
        }
        if(op===111){
            const delta=(v>>31)<<20 | v&0xff000 | v>>>9&2048 | v>>>20&2046
            assert(p+delta!==labels.get('ClaimSlot'),p)
        }
        if(op===35&&(v>>>15&31)===assign.Stack)
            assert([-8,-16].includes(((v>>25)<<5)|d),p)
        checked++
    }
 }
 assert(JSON.stringify(stackWrites)===JSON.stringify([...grow,...shrink].sort((a,b)=>a-b)),stackWrites)
 assert(!labels.has('CompareTree,Tight')&&!labels.has('CompareTree,More'), 'unexpected retry loop')
 assert(!('Pointer' in assign),'persistent reader position')
 assert(![...labels.keys()].some(k=>/^CompareTree,.*(BindAs|GiveBack)/.test(k)))
 return {words,end,branches,borrowed,registers:regs.length,checked,stackWrites,assign}
}
const info=audit(source,current)
console.log(info)
function probe(source) {
const defs=source.slice(0,source.lastIndexOf('\nMain\n')).split('\n').slice(1).join('\n').replace(/\/\/[^\n]*/g,'').split(/(?=^[A-Za-z][A-Za-z0-9_]*(?: |$))/m)
const spec=`
Main _ => ProbeImage Machine(Alphabet(CodeRange ~), FlatRows Kernel ~)
ProbeImage (kit, start, runtime) => Concat (
    ImageWords (runtime, FileSize(start), (0,0,0,0,0,0,0,0), kit)
    EachRequest Packets (Requests ~, kit)
    EachRequest FixedWords kit
    EachReader Readers kit
    ProbeGate (Gate ~, kit)
)
EachRequest
    ~ => ~
    ((_, word) : more) => Append (word, EachRequest more)
EachReader (direct, indirect) => Append (EachRequest direct, EachRequest indirect)
ProbeGate ((_ : words), kit) => Assemble (words, kit)
`
const needed=new Set(spec.match(/[A-Za-z][A-Za-z0-9_]*/g))
for(let n=-1;n!==needed.size;){
    n=needed.size
    for(const d of defs) if(needed.has(d.split(/[ \n]/)[0]))
        for(const w of d.match(/[A-Za-z][A-Za-z0-9_]*/g)) needed.add(w)
}
const src=source.split('\n')[0]+'\n'+defs.filter(d=>needed.has(d.split(/[ \n]/)[0])).join('')+spec
const guest=build(prior,src,'runtime probe')
const {output,status}=run(guest,[])
assert.equal(status,0)
return output
}


const regular=probe(source)
assert.ok(regular.subarray(416,info.end).equals(current.subarray(416,info.end)))
const again=source.replace('FlatRows rows => ExpandRows (rows, CodeRange ~)','FlatRows rows => ExpandRows (rows, Reverse CodeRange ~)')
assert.notEqual(again,source)
assert.ok(regular.equals(probe(again)))
console.log('PASS branch targets, all register operands, independent identities for simultaneous reads and reverse ordering of anonymous keys')

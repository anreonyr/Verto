import assert from 'node:assert/strict'
import {prior,current,run,read} from './Offline.mjs'

// An empty first line is the external-name list. Use latin1 so 0xff
// reaches the guest as one octet, with no replacement or normalization.
const octets=s=>Buffer.from(s,'latin1')
const valid=[
    ['word at EOF','\nMain xs=>xs','X'],
    ['word before LF','\nMain xs => xs\n','X'],
    ['tabs, blank rows, CRLF','\r\n\t // "ignored\r\n\t \r\nMain\r\n\txs=>(65:xs)\r\n','AX'],
    ['comment through EOF','\nMain xs=>xs//"ignored\r\x00\xff','X'],
    ['mixed row separators','// "ignored\r\nMain xs=>F xs//\r"\n\n \t\nF xs => (66:xs)\r\n','BX'],
    ['quoted delimiters','\nMain _=>F"//=>::<=,(){}[]\t"//"\nF "//=>::<=,(){}[]\t"=>(67)','C'],
    ['control octets in quotes','\nMain _=>F"\x00\x7f"\nF "\x00\x7f"=>(68)','D'],
    ['empty quote at EOF','\nF ~ => (69)\nMain _ => F""','E'],
    ['group across rows','\nMain xs => F (\n    70\n    xs\n)\nF (n,xs) => (n:xs)','FX'],
    ['single slash','\nMain xs=> / xs//end\n/ xs => (71:xs)','GX'],
    ['digit within name','\nMain x1=>F2 x1\nF2 xs=>(72:xs)\n\t  ','HX'],
    ['quotes next to punctuation','\nMain _=>F("a","//")\r\nF ("a","//")=>(73)//','I'],
]

// A failure marker is a diagnostic read from the guest's current subject.
// On malformed input, compare it to the seed rather than assigning a meaning
// to every value. The paired cases below also require distinguishable faults.
const invalid=[
    ['empty file',''],['header only','\n'],['no header LF','Main xs => xs'],
    ['empty body','\n \t//"'],['CR in header','\rX\nMain xs=>xs'],
    ['CR before token','\n \t\rMain xs=>xs'],['CR in token','\nMa\rin xs=>xs'],
    ['CR at EOF','\nMain xs=>xs\r'],['CR before CRLF','\nMain xs=>xs\r\r\n'],
    ['open quote at EOF','\nMain _=>"'],['open after quote','\nMain _=>"""'],
    ['LF in quote','\nMain _=>"a\nb"'],['CR in quote','\nMain _=>"a\rb"'],
    ['CRLF in quote','\nMain _=>"a\r\nb"'],['comment inside open quote','\nMain _=>"//'],
    ['unmatched group','\nMain _=> (65//)\n'],['NUL outside quote','\nMain xs=>xs\x00'],
    ['DEL outside quote','\nMain xs=>xs\x7f'],['non-ASCII','\nMain xs=>xs\xff'],
    ['undeclared slash','\nMain xs=> /'],['unknown before comment','\nMain xs=>x//'],
    ['bad decimal','\nMain xs=>1abc'],['other decimal','\nMain xs=>1xyz'],
    ['two decimals','\nMain xs=>1abc\nG _=>1xyz'],
    ['swapped decimals','\nMain xs=>1xyz\nG _=>1abc'],
    ['late CR','\nMain xs=>1abc\nG _=>x\r'],['late LF in quote','\nMain xs=>1abc\nG _=>"\n'],
    ['late EOF in quote','\nMain xs=>1abc\nG _=>"'],['late illegal octet','\nMain xs=>1abc\nG _=>\xff'],
    ['comment shields CR','\nMain xs=>1abc//\r"\xff'],['CR after comment','\nMain xs=>1abc//\r"\xff\n\r'],
]
// One invalid header leaves a compiler constant in the diagnostic
// field. Its number is local to the image. K is the only literal
// shared by Constructor, Use and ReadResolve in either compiler.
function header(image,version,src){
    const rows=read('../results/Symbols'+version+'.tsv').toString().trim().split('\n').slice(1)
        .map(row=>row.split('\t')).map(([addr,name])=>[Number(addr),name])
    const base=image.readUInt32LE(80)
    function atoms(rule){
        const values=new Set()
        rows.forEach(([pc,label],i)=>{
            if(label!==rule)return
            const end=(rows[i+1]?.[0]??base+image.length)-base
            for(let p=pc-base;p<end;p+=8)
                if((image.readUInt32LE(p)&0xffff00ff)===0x03010000)values.add(image[p+1])
        })
        return values
    }
    const use=atoms('Use'), resolve=atoms('ReadResolve')
    const common=[...atoms('Constructor')].filter(x=>use.has(x)&&resolve.has(x))
    assert.equal(common.length,1)
    let lastPC
    const result=run(image,src,5000000000,null,null,null,(_,pc)=>{
        if(pc>=rows[0][0])lastPC=pc
    })
    const failed=rows.findLast(([pc])=>pc<=lastPC)[1]
    assert.equal(result.marker,common[0])
    console.log('header',version,failed,'K',common[0])
    return {...result,failed}
}
const faults=new Map()
let identical=0
for(const [name,program,want] of [...invalid,...valid]){
    const src=octets(program)
    const special=name==='CR in header'
    const a=special?header(prior,14,src):run(prior,src)
    const b=special?header(current,15,src):run(current,src)
    console.log(name,'status',a.status,b.status,'marker',a.marker,b.marker,'length',a.output.length,b.output.length)
    assert.equal(a.status,want===undefined?1:0,name)
    assert.equal(b.status,a.status,name)
    if(special)assert.equal(a.failed,b.failed,name)
    else assert.equal(b.marker,a.marker,name)
    if(a.status){
        assert.equal(a.output.length,0,name)
        assert.deepEqual(b.output,a.output,name)
        faults.set(name,a.marker)
        continue
    }
    // Binary identity is recorded only. Verify both images independently.
    if(a.output.equals(b.output)) identical++
    for(const image of [a.output,b.output]){
        const guest=run(image,octets('X'))
        assert.equal(guest.status,0,name)
        assert.equal(guest.marker,-1,name)
        assert.deepEqual(guest.output,octets(want),name)
    }
}
// Both decimal errors have distinct markers. A subsequent line fault
// dominates both. An illegal token on a later, well-formed line does not.
const marker=name=>faults.get(name)
assert.notEqual(marker('bad decimal'),marker('other decimal'))
assert.notEqual(marker('bad decimal'),marker('CR at EOF'))
for(const name of ['two decimals','late illegal octet','comment shields CR'])
    assert.equal(marker(name),marker('bad decimal'),name)
assert.equal(marker('swapped decimals'),marker('other decimal'))
for(const name of ['late CR','late LF in quote','late EOF in quote','CR after comment'])
    assert.equal(marker(name),marker('CR at EOF'),name)
console.log('PASS',valid.length,'valid and',invalid.length,'invalid line and token boundaries,',
    identical,'identical images, first errors',marker('two decimals'),marker('swapped decimals'),marker('late CR'))

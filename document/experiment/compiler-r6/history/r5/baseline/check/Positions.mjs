import assert from 'node:assert/strict'
// Locate the pair branch, independently of register binding or PC.
// Lwu, Beq(delay), Lwu, Beq(delay), Lwu, Bne(tags), Beq(pair), Bne(atom).
export function sites(elf){
    const code=new Uint32Array(elf.buffer,elf.byteOffset,elf.length/4)
    const sig=[0x6003,0x63,0x6003,0x63,0x6003,0x1063,0x63,0x1063,0x3003,0x3003,0x1063]
    const hits=[]
    for(let i=0;i+sig.length<=code.length;i++)if(sig.every((op,j)=>(code[i+j]&0x707f)===op))hits.push(i)
    assert.equal(hits.length,1)
    const [i]=hits
    assert.equal(code[i+2],code[i+4])
    function target(j){
        const w=code[j]
        return j+(((w>>31<<12)|(w<<4&2048)|(w>>>20&2016)|(w>>>7&30))>>2)
    }
    return [i,target(i+1),target(i+3),target(i+6)]
}

import assert from 'node:assert/strict'
export function checkControl(a,b,ta,tb,id){
    assert.ok(ta.length>0,id)
    assert.deepEqual(ta,tb,id)
    for(const k of ['status','marker','output','allocated','heapPeak','collections'])
        assert.deepEqual(a[k],b[k],id+'/'+k)
}

// Count entry to the seed’s Shared,New, before the signal that selects either
// keeping the pair in place or extending for a single missing edge.
// Both exits use the same stack register and both grow it by eight.
export function extensionSite(elf){
    const w=new Uint32Array(elf.buffer,elf.byteOffset,elf.length/4)
    const rd=x=>x>>>7&31,rs=x=>x>>>15&31,rt=x=>x>>>20&31
    const branch=i=>i+((w[i]>>31<<12|w[i]<<4&2048|w[i]>>>20&2016|w[i]>>>7&30)>>2)
    const sites=[]
    for(let i=0;i+10<w.length;i++){
        if((w[i]&0xfffff07f)!==0x01d00013)continue
        if((w[i+1]&0x707f)!==0x1063||rt(w[i+1])!==rd(w[i])||branch(i+1)!==i+10)continue
        if((w[i+2]&0xfff0707f)!==0x03e01013||(w[i+3]&0x707f)!==0x6063)continue
        if(rs(w[i+3])!==rd(w[i+2])||branch(i+3)!==i+10)continue
        if((w[i+5]&0xfff0707f)!==0x02101013)continue
        const a=w[i+8]
        if((a&0xfff0707f)===0x00800013&&rd(a)===rs(a)&&rd(a)&&w[i+10]===a)sites.push(i)
    }
    assert.equal(sites.length,1,'v14 Shared,New')
    return sites[0]
}
export function extensionStack(elf){
    return elf.readUInt32LE(4*(extensionSite(elf)+8))>>>7&31
}

// A successful loan stores the sum immediately before jumping past
// the no-space path. Verify that this jump reaches Shared,Ready.
export function storeSite(elf){
    const site=extensionSite(elf)
    assert.equal(elf.readUInt32LE(4*(site-2))&0xfe00707f,51)
    assert.equal(elf.readUInt32LE(4*(site-1)),0x0300006f)
    return site-2
}

// Compare the ordered stream of opened delay slots, including the
// prefix before a diagnostic. Each input is checked on both versions.
export function observationOrder(){
    const pending=new Map()
    let observations=0,inputs=0
    return {
        sample(id,events){
            const key=id.slice(id.indexOf('/')+1)
            const previous=pending.get(key)
            if(!previous)pending.set(key,events)
            else{
                assert.deepEqual(events,previous,id)
                observations+=events.length
                inputs++
                pending.delete(key)
            }
        },
        verify(){
            assert.equal(pending.size,0)
            assert.ok(inputs>0&&observations>0)
            console.log('matched',inputs,'inputs and',observations,'delay openings')
        }
    }
}

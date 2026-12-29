// Offline, standalone RV64I interpreter for the relocation tests.
// Only three guest syscalls are implemented. They access the supplied arrays.
import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
import assert from 'node:assert/strict'
if (!process.permission || ['net','child','addons','fs.write'].some(k=>process.permission.has(k))) {
    throw Error('Run with node --permission --allow-fs-read=. and no other grants')
}
export const read = path => readFileSync(new URL(path,import.meta.url))
export const hash = data => createHash('sha256').update(data).digest('hex')
export const source = read('../Verto.vt').toString()
export const current = process.argv.includes('--seed-only') ? null : read('../Verto.elf')
export const prior = read('Head.elf')
export const base = prior.readUInt32LE(prior.readUInt32LE(32)+16)
const U = 4294967296
const slot = 32

// Recover the allocation sites from the emitted code, independently of
// physical registers and addresses. Refuse ambiguous or changed layouts.
function probes(elf, code, base, boot) {
    const rd = w => w>>>7&31, rs = w => w>>>15&31, rt = w => w>>>20&31
    const ld = w => (w&0x707f)===0x3003
    const sd = (w,n) => (w&0x707f)===0x3023 && ((w>>25<<5)|rd(w))===n
    const move = (w,r) => (w&0xfff0707f)===19 && rs(w)===r
    const addr = i => base+4*i
    const branch = i => {
        const w=code[i]
        return i+((w>>31<<12 | w<<4&2048 | w>>>20&2016 | w>>>7&30)>>2)
    }
    const sites = (from,to,test) => {
        const found=[]
        for(let i=from;i<to;i++) if(test(code[i],i)) found.push(i)
        return found
    }
    const one = (xs,name) => {
        if(xs.length!==1) throw Error('expected one '+name+' site, found '+xs.length)
        return xs[0]
    }
    // Bne Free,Zero / Bne Limit,Heap / Jal Zero,Scan.
    // The first taken edge copies Free to Work and then pops the list.
    const claim=one(sites(boot,code.length-2,(w,i)=>{
        if((w&0x1f0707f)!==0x1063 || (code[i+1]&0x707f)!==0x1063 ||
           (code[i+2]&0xfff)!==111) return false
        const free=rs(w), j=branch(i)
        return free && move(code[j],free) && ld(code[j+1]) && code[j+1]>>20===0 &&
            rs(code[j+1])===free && rd(code[j+1])===free
    }),'ClaimSlot')
    const free=rs(code[claim]), limit=rs(code[claim+1]), heap=rt(code[claim+1])
    const reuse=branch(claim)+1, fresh=branch(claim+1)+1
    const jump=code[claim+2]
    const scan=claim+2+((jump>>31<<20 | jump&1044480 | jump>>>9&2048 | jump>>>20&2046)>>2)
    assert.ok(sd(code[scan],32) && sd(code[scan+1],40) && rs(code[scan])===rs(code[scan+1]),'Scan')
    // The initial stack and heap loads point at adjacent pool entries.
    // The next entry is the argument transfer just before the entry jump.
    const init=one(sites(boot,claim,(w,i)=>ld(w) && rd(w)===heap && ld(code[i-1]) &&
        rs(w)===rs(code[i-1]) && (w>>20)===(code[i-1]>>20)+8),'heap load')
    const pool=code[init]>>20, stack=rd(code[init-1])
    const entryLoad=one(sites(boot,claim,(w,i)=>ld(w) && rs(w)===rs(code[init]) &&
        w>>20===pool+8 && (code[i+1]&0xfff07fff)===103 && rs(code[i+1])===rd(w)),'entry load')
    const subject=rs(code[entryLoad-1])
    const stackBase=elf.readUInt32LE(pool-8), heapBase=elf.readUInt32LE(pool)
    const entry=(elf.readUInt32LE(pool+8)-base)/4
    assert.ok(entry>scan && entry<code.length && Number.isInteger(entry),'entry')
    assert.ok(new Set([stack,heap,free,limit,subject]).size===5,'register probes')
    const bumps=sites(boot,entry,w=>(w&0x707f)===19 && rd(w)===heap && rs(w)===heap && w>>20===slot)
    assert.ok(move(code[fresh-1],heap) && bumps.length===2 && bumps.includes(fresh),'frontier sites')
    const input=bumps.find(i=>i!==fresh)
    assert.ok(input<claim && move(code[input-1],heap),'input frontier')
    // Both release paths link the old free list at Limit and then install Limit.
    const release=sites(scan,entry,(w,i)=>sd(w,0) && rt(w)===free && rs(w)===limit &&
        move(code[i+1],limit) && rd(code[i+1])===free)
    assert.equal(release.length,2,'release sites')
    return {stack,heap,subject,stackBase,heapBase,scan:addr(scan),reuse:addr(reuse),
        fresh:addr(fresh),input:addr(input),releaseA:addr(release[0]),releaseB:addr(release[1])}
}
export function run(elf, input, budget=5000000000, inspect, visits, trace, observe) {
    if(!Buffer.isBuffer(input)) input=Buffer.from(input)
    if(elf.readUInt32LE(0)!==0x464c457f)throw Error('ELF')
    const headers=elf.readUInt32LE(32), data=headers+elf.readUInt16LE(54)
    const base=elf.readUInt32LE(headers+16), writable=elf.readUInt32LE(data+16)
    const end=base+elf.length, code=new Int32Array(elf.length/4)
    Buffer.from(code.buffer).set(elf)
    let pc=code[6], readCount=0, peak=0
    const boot=(pc-base)>>>2
    const {stack,heap,subject,stackBase,heapBase,scan,reuse,fresh,input:readSlot,releaseA,releaseB}
        = probes(elf,code,base,boot)
    // The nonfree peak includes dead nodes until they are actually returned.
    // Count every claim, even when the frontier remains unchanged.
    const returned=new Set()
    let allocatedSlots=0, inputSlots=0, freshSlots=0, reusedSlots=0
    let releasedSlots=0, peakSlots=0, collections=0
    function claim() {
        allocatedSlots++
        peakSlots=Math.max(peakSlots,allocatedSlots-releasedSlots)
    }
    // Optional observer of the actual delay entry. Follow the jump from
    // its inspection column, then verify the result register and load.
    let demand=0
    if(trace) {
        const gate=elf.readUInt32LE(boot*4-8)+12
        const jump=code[(gate-base)/4]
        assert.equal(jump&4095,111)
        demand=gate+((jump>>31<<20)|(jump&1044480)|(jump>>>9&2048)|(jump>>>20&2046))
        const read=code[(demand-base)/4]
        assert.equal(read&0x707f,0x3003)
        assert.equal(read>>>15&31,10)
        assert.equal(read>>20,24)
    }
    const low=new Uint32Array(32), high=new Uint32Array(32)
    low[2]=U-4096
    high[2]=1
    const pages = new Array(8192)
    for(let i=0;i<end;i+=1048576){
        const buf=pages[i>>>20]=new Uint32Array(262144)
        const a=Math.max(i,base)
        Buffer.from(buf.buffer).set(elf.subarray(a-base,a-base+Math.min(end-a,i+1048576-a)),a-i)
    }
    const output=[]
    const peek = p => (pages[Math.floor(p/1048576)]?.[(p&1048575)>>>2]??0)
    for(let n=1;n<=budget;n++){
        const at=pc
        if(observe)observe(n,pc,low,high,readCount,output,pages,returned)
        if(at===demand&&trace)trace.push((low[10]+high[10]*U-heapBase)/slot)
        if(visits)visits[(at-base)>>>2]++
        if((pc&3)||pc<base||pc>=end)throw Error('pc '+pc)
        const word=code[(pc-base)>>>2], dst=(word>>>7)&31, a=(word>>>15)&31, b=(word>>>20)&31
        const f=word>>>12&7, l=low[a], h=high[a], k=word>>20
        let v=0,w=0,p,index,page
        pc+=4
        switch(word&127){
        case 19:
            if(f===0){
                if(at===readSlot){inputSlots++;claim()}
                if(at===fresh){freshSlots++;claim()}
                v=(l+k)>>>0
                w=h+(k<0?-1:0)+(v<l?1:0)
            }else if(f===1&&k>=0&&k<64){
                if(k>=32)w=l<<(k-32)
                else {v=l<<k;w=(h<<k)|(k?l>>>(32-k):0)}
            }else if(f===5&&k>=0&&k<64){
                if(k>=32)v=h>>>(k-32)
                else {v=(l>>>k)|(k?h<<(32-k):0);w=h>>>k}
            }else throw Error('shift')
            break
        case 51:
            if(f||word>>>25)throw Error('add')
            v=(l+low[b])>>>0
            w=h+high[b]+(v<l?1:0)
            break
        case 55:
            v=word&-4096
            w=v>>31
            break
        case 99:{
            const eq=l===low[b]&&h===high[b]
            if(f!==0&&f!==1&&f!==6)throw Error('branch')
            if(f===6 ? (h<high[b]||(h===high[b]&&l<low[b])) : (f===0?eq:!eq))
                pc=at+((word>>31<<12)|(word<<4&2048)|(word>>20&2016)|(word>>7&30))
            continue
        }
        case 111:
            v=pc
            pc=at+((word>>31<<20)|(word&1044480)|(word>>9&2048)|(word>>20&2046))
            break
        case 103:
            if(f||h>1)throw Error('indirect')
            v=pc
            pc=(l+k)&~1
            break
        case 3:
            p=h*U+l+k
            if((p&7)||p<base||(p>end-8&&p<writable)||p>=2*U||(f!==3&&f!==6))throw Error('read '+p+' at '+at)
            if(at===reuse){
                if(!returned.delete(p)) throw Error('unreleased slot '+p)
                reusedSlots++
                claim()
            }
            page=pages[Math.floor(p/1048576)]
            index=(p&1048575)>>>2
            if(page){v=page[index];w=f===3?page[index+1]:0}
            break
        case 35:
            p=h*U+l+((word>>25<<5)|dst)
            if((p&7)||p<writable||p>=2*U||f!==3)throw Error('write '+p+' at '+at)
            if(at===scan) collections++
            if(at===releaseA || at===releaseB) {
                if(p<heapBase || p>=low[heap]+high[heap]*U || (p-heapBase)%slot || returned.has(p))
                    throw Error('invalid release '+p)
                returned.add(p)
                releasedSlots++
            }
            page=pages[Math.floor(p/1048576)]??=new Uint32Array(262144)
            index=(p&1048575)>>>2
            page[index]=low[b]
            page[index+1]=high[b]
            continue
        case 115:{
            if(word!==115)throw Error('sys')
            if(low[17]===93){
                const status=low[10]&255
                const marker=status?(peek(peek(peek(peek(low[subject]+16)+8)+8)+8)>>>8)&255:-1
                const advance=low[heap]+high[heap]*U-heapBase
                assert.equal(advance,(inputSlots+freshSlots)*slot)
                assert.equal(allocatedSlots,inputSlots+freshSlots+reusedSlots)
                assert.equal(allocatedSlots-releasedSlots,advance/slot-returned.size)
                if(inspect)inspect({status,peek,heapBase,frontier:heapBase+advance,returned})
                return {status,marker,output:Buffer.from(output),steps:n,heap:advance,stack:peak-stackBase,
                    inputSlots,freshSlots,reusedSlots,releasedSlots,allocatedSlots,peakSlots,
                    heapPeak:peakSlots*slot,allocated:allocatedSlots*slot,collections}
            }
            p=low[11]+high[11]*U
            if(p<writable||p>=2*U||low[12]!==1)throw Error('io')
            page=pages[Math.floor(p/1048576)]??=new Uint32Array(262144)
            index=(p&1048575)>>>2
            const shift=(p&3)*8
            if(low[17]===63&&low[10]===0){
                if(readCount===input.length){low[10]=0;continue}
                page[index]=(page[index]&~(255<<shift))|input[readCount++]<<shift
            }else if(low[17]===64&&low[10]===1)output.push(page[index]>>>shift&255)
            else throw Error('unexpected syscall')
            low[10]=1
            high[10]=0
            continue
        }
        default:throw Error('op '+word+' at '+at)
        }
        if(dst){
            low[dst]=v;high[dst]=w
            if(dst===stack&&v>peak)peak=v
        }
    }
    throw Error('instruction budget')
}
export function build(compiler,src,name){
    const {status,output,steps,stack,heap}=run(compiler,src)
    assert.equal(status,0,name)
    assert.equal(output.readUInt32LE(0),0x464c457f)
    assert.equal(output.readUInt32LE(96),output.length)
    console.log(name,output.length,steps,heap,stack,hash(output))
    return output
}

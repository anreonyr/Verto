import {readFileSync as read} from 'node:fs'
import {createHash} from 'node:crypto'
import assert from 'node:assert/strict'
const digest = f => createHash('sha256').update(read(f)).digest('hex')
const core = read('Rewrite.vt')
assert.equal(core.toString().split(/\r?\n/).filter(l=>l.trim() && !l.startsWith('//')).length,21)
assert.equal(digest('Rewrite.vt'),'b9f940eb35a24c8d3fcfd479edda42654886f4e311c75db421f48c7b67a62666')
for(const version of ['Share','Delta']){
 const name='Verto-RING-10-'+version
 const src=read(name+'.vt')
 assert(src.includes(core))
 const kernel=src.toString().split("Kernel ~ => (")[1].split("\n)")[0]
 let pc=416
 for (const line of kernel.split('\n')){
  // The field offset +24 describes record layout, outside the PC label range.
  const label=line.match(/^    \/\/ \+(\d{3,})\b/)
  if(label)assert.equal(pc,+label[1],line)
  if(line.trim() && !line.trim().startsWith('//'))pc+=line.includes("PackRefs")?8:line.includes("SplitRefs")?16:4
 }
 assert.equal(pc,version==='Delta'?3264:2832)
 const elf=read(name+'.elf')
 assert.equal(elf.readUInt16LE(18),243)
 assert.equal(elf.readBigUInt64LE(24),65536n+416n)
 console.log(version, 'Core bytes',core.length,'kernel end',pc,'ELF',elf.length,digest(name+'.elf'))
}
const stats=Object.fromEntries(read('measurements.jsonl','utf8').trim().split(/\r?\n/).map(x=>{const s=JSON.parse(x);return[s.task,s]}))
const {baseline:b,generation1:g1,generation2:g2,generation3:g3,cross:c,bridge:h,fixed:f}=stats
const peak=JSON.parse(read('peak.json','utf8'))
assert.equal(peak.instructions,g3.instructions)
assert.equal(peak.frontier,g3.heapPeak)
assert.equal(peak.reachable,g3.largestLiveAtScan)
assert.equal(peak.reachable,peak.incoming0+peak.incoming1+peak.incoming2+peak.incoming3plus)
assert.equal(peak.reachable,peak.pair+peak.delay+peak.atom+peak.nil+peak.inProgress)
assert.ok(peak.reachable<=peak.slots && peak.slots*32<=peak.frontier)
assert.ok(peak.round<=g3.rounds && peak.mostIncoming>=3)
assert.equal(b.hash,digest('Verto-RING-10-Share.elf'))
assert.equal(g2.hash,g3.hash)
assert.equal(g3.hash,digest('Verto-RING-10-Delta.elf'))
assert.equal(g1.output,g2.running)
assert.equal(g2.output,g3.running)
assert.equal(c.hash,h.hash)
assert.equal(c.output,f.running)
for(const [x,y] of [[b,f],[g2,g3],[c,h]]){
 for(const field of ['hash','events','eventHash','creates','opens','logicalBytes'])assert.equal(x[field],y[field])
}
for(const x of Object.values(stats)){
 assert.equal(x.requests*24,x.logicalBytes)
 assert.equal(x.heapPeak+x.reused*x.cellBytes,x.requestedBytes)
 assert.equal(x.freed-x.reused,x.freeAtExit)
}
for(const x of [b,g1,g2,h]) {
 assert.ok(x.cellBytes===24 && x.rounds===x.fullPasses && x.rounds>0)
}
for(const x of [g3,c,f]) {
 assert.equal(x.cellBytes,32)
 assert.equal(x.fullPasses,0)
 assert.equal(x.skipped+x.cascades,x.freed)
 assert.ok(x.expanded>0 && x.changed>0 && x.candidates>x.expanded)
 assert.ok(x.reused>0 && x.rounds>=x.grants)
 assert.ok(x.largestLiveAtScan*x.cellBytes <= x.heapPeak)
}
for(const filename of ['pressure.log','stress.log']){
 const data=read(filename,'utf8')
 assert.ok(data.includes('PASS 144 checks in 12 programs including 24 expected failures'))
 const run=[...data.matchAll(/ Delta n=(\d+) .*scans=(\d+) reused=(\d+) events=(\d+)/g)]
 assert.equal(run.length,72)
 console.log(filename,'guest runs, runs with reuse, total scans',run.length,run.filter(x=>+x[3]>0).length,run.reduce((a,x)=>a+Number(x[2]),0))
}
const pairs=new Map()
for(const l of read('depth.log','utf8').split(/\r?\n/)){
 const m=l.match(/^(\w+) (Share|Delta) n=(\d+) out=(\d+) rc=(\d+) steps=(\d+) heap=(\d+) peak=(\d+) calls=(\d+) forces=(\d+)/)
 if(!m)continue
 const key=m[1]+' '+m[3]
 if(!pairs.has(key))pairs.set(key,{})
 pairs.get(key)[m[2]]=m.slice(4).map(Number)
}
assert.equal(pairs.size,66)
const totals=Array.from({length:7},()=>[0,0,0])
for(const {Share:x,Delta:y} of pairs.values()){
 x.forEach((v,i)=>{totals[i][1+Math.sign(y[i]-v)]++})
}
for(const i of [0,1,5,6])assert.equal(totals[i][1],66)
assert.equal([...read('tests.log','utf8').matchAll(/passed (\d+)/g)].reduce((a,r)=>a+Number(r[1]),0),644)
assert.equal([...read('high.log','utf8').matchAll(/exact=True/g)].length,2)
assert.match(read('ages.log','utf8'),/PASS 60 checks in 6 programs, BaselineOnly=False counters=True trace=True/)
assert.match(read('depth.log','utf8'),/PASS 132 checks including 26 expected clean failures/)
console.log('Lower, same, higher by paired depth test')
console.log('instructions',totals[2],'heap',totals[3],'peak',totals[4])
console.log('Verified both cores, PC labels, fixed point, trace, paired checks and logs')

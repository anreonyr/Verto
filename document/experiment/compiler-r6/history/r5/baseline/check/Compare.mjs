import assert from 'node:assert/strict'
import {current, prior, build, run} from './Offline.mjs'
import {frequentScans} from './Interval.mjs'

// Deferred right edges on BOTH sides. A rule that restarted at the root
// after every demand would repeatedly traverse the same left spine.
const deep = `
Main xs => Same ((Build (xs, (65,66)),Build (xs, (65,66))), ~, ~)
Same
    @(x, x) => (89)
    _ => (78)
Build
    (~,p) => p
    ((x : xs),p) => Build (xs, (p : Hold x))
Hold x => x
`
const source = `
Main
    (0 : xs) => Compare (Build (xs, Grow (xs, (65))), Build (xs, Grow (xs, (65))))
    (1 : xs) => Compare (Build (xs, Grow (xs, (65))), Build (xs, Grow (xs, (66))))
    (2 : xs) => Same ((Build (xs, Fault (~, (76))), Build (xs, Fault (~, (82)))), ~, ~)
    (3 : xs) => Same ((Build (xs, 65), Build (xs, Fault (~, (82)))), ~, ~)
    (4 : xs) => Alias Build (xs, Grow (xs, (65)))
    (5 : xs) => Shift Build (xs, (65))
    (6 : xs) => Reverse Build (xs, (65))
    (7 : xs) => Same ((Build (xs, (65 : Fault (~, (76)))), Build (xs, (66 : Fault (~, (82))))), ~, ~)
    (8 : xs) => Alias Build (xs, Fault (~, (76)))
    (9 : xs) => Cross (Build (xs, (65)), Build (xs, (65)))
Compare (p, q) => Check ((p, q), p, q)
Check row :: @(x, x) => Yes row
Check row => No row
Yes (_, p, q) => Flat (89, p, q)
No (_, p, q) => Flat (78, p, q)
Alias p => Compare (p, p)
Shift p => Compare (p, (p : 90))
Reverse p => Compare ((p : 90), p)
Cross (p, q) => Compare ((p : q), (q : p))
Grow
    (~, p) => p
    ((x : xs), p) => Grow (xs, (x : p))
Flat #xs => xs
Fault (0, _) => 90
` + deep.slice(deep.indexOf('\nSame\n'))

for (const [version, compiler] of [['v14',prior], ['v15',current]]) {
    const guest = build(compiler, deep, version+' deep')
    for (const n of [0,1,2,128,256,512,1024,8192,65536]) {
        const r=run(guest, Buffer.alloc(n,77))
        assert.equal(r.status,0)
        assert.deepEqual(r.output,Buffer.of(89))
        console.log(version,n,r.steps,r.allocated,r.heapPeak,r.stack,guest.length,r.collections)
    }
    const full = build(compiler, source, version+' compare')
    for (const [key,program] of [['normal',full],['4K',frequentScans(full)]]) {
        let count=0,scans=0,failures=0
        for (const n of [0,1,2,3,31,127,128,129,513,1025,4097]) {
            const xs=Array.from({length:n},(_,i)=>(i*73+11)&255)
            const p=[65,...xs],a=[...xs].reverse().concat(p),b=[...xs].reverse().concat(66,xs)
            const want=[[89,...a,...a],[78,...a,...b],76,82,[89,...a,...a],
                [78,...p,...p,90],[78,...p,90,...p],[78],76,[89,...p,...p,...p,...p]]
            for (const [tag,out] of want.entries()) {
                const id=[version,key,n,tag].join('/')
                const fail=Number.isInteger(out)
                const r=run(program,[tag,...xs],250_000_000)
                assert.equal(r.status,+fail,id)
                assert.equal(r.marker,fail?out:-1,id)
                assert.deepEqual(r.output,Buffer.from(fail?[]:out),id)
                count++; scans+=r.collections; failures+=+fail
            }
        }
        assert.ok(scans>count)
        console.log('PASS',version,key,{count,scans,failures})
    }
}

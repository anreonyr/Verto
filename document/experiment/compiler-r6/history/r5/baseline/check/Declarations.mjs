import {run,current,prior} from './Offline.mjs'
import assert from 'node:assert/strict'

// The producer of each name may move. What matters is which repeated
// occurrences agree, including copies created by a branch.
const cases=[
    ["declaration on right", "\nMain ~ => Read !Apple\nRead\n    ?Apple => (65)\n    _ => (66)\n", "A"],
    ["forward reference", "\nMain ~ => Read Apple\nRead\n    !Apple => (65)\n    _ => (66)\n", "A"],
    ["local sharing", "\nMain ~ => Read (!Apple,Apple)\nRead\n    (#x,#x) => (65)\n    _ => (66)\n", "A"],
    ["separate groups", "\nMain ~ => Read ((!Apple),(!Apple))\nRead\n    (#x,#x) => (65)\n    _ => (66)\n", "B"],
    ["two local heads", "\nMain ~ => Read ((!Apple),(!Apple))\nRead\n    ((#x),(#x)) => (65)\n    _ => (66)\n", "B"],
    ["forward in group", "\nMain ~ => Read (Apple,!Apple)\nRead\n    (#x,#x) => (65)\n    _ => (66)\n", "A"],
    ["two declarations", "\nMain ~ => Read (!Apple,!Apple)\nRead _ => (65)\n", 65],
    ["duplicate at root", "\nMain ~ => Read !Apple\nRead !Apple => (65)\n", 65],
    ["undefined name", "\nMain ~ => Read Apple\nRead ?Apple => (65)\n", 65],
    ["first pattern", "\nMain ~ => Read !Apple\nRead\n    ?Apple => (65)\n    ?Apple => (66)\n", "A"],
    ["two distinct declarations", "\nMain ~ => Read !Apple\nRead !Apple\n    => (65)\n    => (66)\n", 65],
    ["top level from arm", "\nMain ~ => Run (0)\nRun\n    (0) => Select !Apple\n    (1) => Select Apple\nSelect ?Apple => (65)\n", "A"],
    ["duplicate in branches", "\nMain ~ => Run (0)\nRun\n    (0) => Select !Apple\n    (1) => Select !Apple\nSelect ?Apple => (65)\n", 65],
    ["local before external", "Apple\nMain ~ => Read (!Apple,Apple)\nRead\n    (#x,#x) => (65)\n    _ => (66)\n", "A"],
    ["shadow external", "Apple\nMain ~ => Read ((!Apple),Apple)\nRead\n    ((#x),#x) => (65)\n    _ => (66)\n", "B"],
    ["pair match", "\nMain ~ => Tag (!Apple,Apple)\nTag (#same,#same) => (88)\n", "X"],
    ["separate vertical items", "\nMain ~ => Read (\n    !Apple\n    Apple\n)\nRead\n    (#x,#x) => (65)\n    _ => (66)\n", 65],
    ["shared declaration before fork", "\nMain ~ => Read Apple\nRead !Apple\n    => (65)\n    => (66)\n", "A"],
    ["duplicate left first", "\nMain ~ => Read (!Apple,!Apple,!Berry,!Berry)\nRead _ => (65)\n", 65],
    ["duplicate right first", "\nMain ~ => Read (!Berry,!Berry,!Apple,!Apple)\nRead _ => (65)\n", 66],
]
for(const [name,src,want] of cases){
    const results=[]
    for(const m of [prior,current]){
        const r=run(m,src)
        if(typeof want==='number'){
            results.push([r.status,r.marker,r.output.length])
            assert.deepEqual(results.at(-1),[1,want,0],name)
        }else{
            assert.equal(r.status,0,name)
            const trace=[]
            const g=run(r.output,[],30000000,null,null,trace)
            results.push([g.status,g.marker,g.output.toString('latin1'),trace])
            assert.deepEqual(results.at(-1).slice(0,3),[0,-1,want],name)
        }
    }
    assert.deepEqual(...results,name)
    console.log(name,JSON.stringify(results[0]))
}
console.log('PASS',cases.length,'declaration and failure order cases')

import assert from 'node:assert/strict'
import {current, prior, build, read, run} from './Offline.mjs'

// The projection emitted for #xs recursively computes the tail with a
// pending head. Put it under ordinary returns, shared returns and guards.
const source = JSON.parse(read('Inputs.json')).Extra
// Walk prepends each block, so visit the input backwards while keeping
// the order *inside* a block. Share duplicates each element, then the list.
function expected(tag, xs) {
    const a = [...xs, 65, 66]
    const b = [...xs, 67, 68]
    switch (tag) {
        case 0: return [...xs].reverse().flatMap(x =>
            x === 0 ? [] : x === 1 ? [80, 81] : x === 2 ? [82] : [x]).concat(65, 66)
        case 1: return b.concat(b)
        case 2: return [a[0], 90, ...a]
        case 3: return [33, ...a, 67, 68, ...xs, 34]
        case 4: return a[0] === 255 ? [78] : [a[0], 89, ...a.slice(1), ...xs]
        case 5: return 76
        case 6: return 82
        case 7: return [65]
        case 8: return [89]
        case 9: return a
        case 10: {
            const list = [...xs].reverse().flatMap(x => [x, x]).concat(65, 66)
            return list.concat(list)
        }
        case 11: return 76
    }
}

for (const [name, compiler] of [['v14', prior], ['v15', current]]) {
    const program = build(compiler, source, name + '-extra')
    let passed = 0
    function check(tag, xs) {
        const want = expected(tag, xs)
        const failure = typeof want === 'number'
        const label = [name, tag, xs.length, xs[0]].join('/')
        const r = run(program, [tag, ...xs], 200_000_000)
        assert.equal(r.status, +failure, label)
        assert.equal(r.marker, failure ? want : -1, label)
        assert.deepEqual(r.output, Buffer.from(failure ? [] : want), label)
        passed++
        if (xs.length > 1000) console.log(name, tag, xs.length, r.steps, r.heap, r.stack, r.output.length, r.allocated, r.heapPeak, r.collections)
    }
    for (let tag = 0; tag <= 11; tag++) {
        for (const xs of [[], [0], [255], [1, 0, 2, 128, 255, 10]]) check(tag, xs)
    }
    for (const [tag, n] of [[0, 32_769], [10, 16_385], [11, 16_385]]) {
        check(tag, Array.from({length: n}, (_, i) => (i * 73 + (i >>> 8)) & 255))
    }
    console.log('PASS', name, passed)
}

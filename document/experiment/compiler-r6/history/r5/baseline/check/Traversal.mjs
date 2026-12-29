import assert from 'node:assert/strict'
import {build, current, prior, run} from './Offline.mjs'

// Each step of Left has the old tree as its head. Its unvisited tail is
// itself suspended. Direct builds the same shape without those delays.
// After a projection, test the original shape and read the two fields again.
const source = `
Main
    (0 : xs) => Flat Left (xs, (65, 66))
    (1 : xs) => Check (Left (xs, (65, 66)), Direct (xs, (65, 66)), (65, 66 : xs))
    (2 : xs) => Again Left (xs, (65, 66))
    (3 : xs) => Again Nest (xs, (65, 66))
    (4 : xs) => Retry Left (xs, (65, 66))
    (5 : xs) => Flat Mixed (xs, (65, 66))
    (6 : xs) => Forms ((65, Left (xs, ~), Fault (~, (76))), (66, Fault (~, (82))))
    (7 : xs) => Forms ((65, Left (xs, ~)), (66, Fault (~, (82))))
    (8 : xs) => Trees (((65, Left (xs, ~), Fault (~, (76))), (66, Fault (~, (82)))), ~, ~)
    (9 : xs) => (87 : Nest (xs, Fault (~, (76))))
    (10 : xs) => (87 : Nest (xs, (65, 66)))
    (11 : xs) => Aliased Left (xs, Fault (~, (76)))
    (12 : xs) => Flat (Left (xs, (65, 66)), Fault (~, (82)))
    (13 : xs) => Again Left (xs, Grow (xs, (65, 66)))
    (14 : xs) => Flat (Left (xs, Grow (xs, Fault (~, (76)))), Fault (~, (82)))
    (15 : xs) => (65, Nest (xs, 66), 67)
    (16 : xs) => Flat (65, Nest (xs, ~), 67)
Left
    (~, p) => p
    ((x : xs), p) => Left (xs, (p : Hold x))
Direct
    (~, p) => p
    ((x : xs), p) => Direct (xs, (p : x))
Grow
    (~, p) => p
    ((x : xs), p) => Grow (xs, (x : p))
Hold x => x
Flat #xs => xs
Check (p, q, r) => Match (p, q, r, p, q)
Match (#x, #x, #x, p, q) => Restore ((p, q), p, ~)
Restore row :: @(x, x) => Recover row
Recover (_, p, _) => Rotate p
Rotate (left : right) => Flat (right, left, right)
Again p => Flat (p, Rotate p, Flat (p, p), p)
Retry p => Try ((p, 67), (p, 68), (p, 67), p)
Try
    (#x, #x, _, _) => (78)
    (#x, _, #x, p) => Rotate p
Mixed
    (~, p) => p
    ((x : xs), p) => Mixed (xs, ((p : Piece x) : Empty x))
Piece
    0 => ~
    1 => (80 : 81)
    2 => (82)
    x => x
Empty _ => ~
Nest
    (~, p) => p
    ((x : xs), p) => Nest (xs, Flat (p : Risk x))
Risk
    0 => Fault (~, (82))
    1 => Fault (~, (76))
    _ => ~
Fault (0, _) => 90
Forms
    (#x, #x) => (89)
    _ => (78)
Trees
    @(x, x) => (89)
    _ => (78)
Aliased p => Forms (p, p)
`

import {frequentScans} from './Interval.mjs'

// Compute observations from the input alone. No other guest is the oracle.
function expected(tag, xs) {
    const leaves = [65, 66, ...xs]
    const rotate = a => [a.at(-1), ...a]
    const again = a => a.concat(rotate(a), a, a, a)
    switch (tag) {
        case 0: return leaves
        case 1:
        case 4: return rotate(leaves)
        case 2: return again(leaves)
        case 3: return again([65, 66])
        case 5: return [65, 66, ...xs.flatMap(x =>
            x === 0 ? [] : x === 1 ? [80, 81] : x === 2 ? [82] : [x])]
        case 6:
        case 9:
        case 11:
        case 14: return 76
        case 7:
        case 12: return 82
        case 8: return [78]
        case 10: return xs[0] === 0 ? 82 : 76
        // Grow starts allocating only after all of Left's tails are pending.
        case 13: return again([...xs].reverse().concat(leaves))
        case 15: return [65, 66, 67]
        case 16: return [65, 67]
    }
}

function exercise(label, elf, depths, deep) {
    let count = 0, failures = 0, scans = 0, reused = 0
    function check(tag, n, reverse = false) {
        let xs = Array.from({length: n}, (_, i) => (73 * i + (i >>> 8)) & 255)
        if ([3, 9, 10, 15, 16].includes(tag)) xs = xs.map(x => Math.max(2, x))
        // Each nested projection waits for its own right child. Only the
        // oldest failing child is observed, even after a valid output prefix.
        if (tag === 9) xs.push(0)
        if (tag === 10) xs = reverse ? [1, ...xs, 0] : [0, ...xs, 1]
        const want = expected(tag, xs)
        const failure = typeof want === 'number'
        const id = [label, tag, n, reverse].join('/')
        const r = run(elf, [tag, ...xs], 250_000_000)
        assert.equal(r.status, +failure, id)
        assert.equal(r.marker, failure ? want : -1, id)
        assert.deepEqual(r.output, Buffer.from(failure ? [] : want), id)
        count++
        failures += +failure
        scans += r.collections
        reused += r.reusedSlots
        if (n > 1024) console.log(label, tag, n, r.steps, r.stack, r.allocated, r.heapPeak, r.collections)
    }
    for (const n of depths) {
        for (let tag = 0; tag <= 16; tag++) check(tag, n)
        check(10, n, true)
    }
    for (const [tag, n] of deep) check(tag, n)
    assert.ok(scans > count && reused > 0, label)
    console.log('PASS', label, {count, failures, scans, reused})
}

for (const [name, compiler] of [['prior', prior], ['current', current]]) {
    const elf = build(compiler, source, name + ' traversal')
    exercise(name, elf, [0, 1, 2, 3, 31, 32, 33],
        [[0, 16385], [3, 8192], [5, 4097], [10, 8192], [13, 8193]])
    exercise(name + '-4K', frequentScans(elf), [127, 128, 129, 513], [])
}

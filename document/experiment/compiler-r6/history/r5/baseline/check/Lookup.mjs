import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {build, current, prior, run, source} from './Offline.mjs'

// The argument is the old Verto.vt recovered from the reverse patch.
// Compile the actual table rules from each source with its matching ELF.
if (!process.argv[2]) throw Error('expected the previous Verto.vt path')
const previous = readFileSync(process.argv[2], 'utf8')
const oldSeen = `Seen
    (?Absent) => (78)
    ((?Hit, _)) => (89)`
const newSeen = `Seen
    (~) => (78)
    ((_)) => (89)`

function table(text, old) {
    const start = text.indexOf('// 1d   ')
    const end = text.indexOf('// 2    ', start)
    assert.ok(start >= 0 && end > start, 'missing table section')
    const rows = text.slice(start, end)
    assert.equal(rows.includes('?Absent'), old)
    return (old ? 'Hit Absent\n' : '\n') + rows + (old ? oldSeen : newSeen)
}

// A numeric expectation identifies the first observed fault. A string
// gives the entire output. Y and N distinguish presence from absence.
const cases = [
    ['empty table skips key', 'N',
        'Seen (Lookup(Fault(~, (76)), ~))'],
    ['other bucket skips its contents', 'N',
        'Seen (Lookup((65, 1), ((66, Fault(~, (76))))))'],
    ['a hit can leave the value pending', 'Y',
        'Seen (Lookup((65, 1), ((65, (((65, 1), Fault(~, (76))))))))'],
    ['an empty value counts as a hit', 'Y',
        'Seen (Lookup((65, 1), ((65, (((65, 1), ~))))))'],
    ['a hit skips both row tails', 'H',
        'ItemsOf (Lookup((65, 1), ((65, (((65, 1), (72)) : Fault(~, (76)))) : Fault(~, (82)))))'],
    ['a different key skips its value', 'B',
        'ItemsOf (Lookup((65, 1), ((65, (((65, 2), Fault(~, (76))), ((65, 1), (66)))))))'],
    ['first of two matching rows', 76,
        'ItemsOf (Lookup((65, 1), ((65, (((65, 1), Fault(~, (76))), ((65, 1), Fault(~, (82))))))))'],
    ['only the first matching bucket participates', 'N',
        'Seen (Lookup((65, 1), ((65, (((65, 2), Fault(~, (76))))), (65, (((65, 1), (65)))))))'],
    ['shadowed value stays pending', 'A',
        'ItemsOf (Lookup((65, 1), BindKey(((65, 1), (65)), Insert((65, 1), Fault(~, (76)), ~))))'],
    ['different keys share a bucket', 'B',
        'ItemsOf (Lookup((65, 1), BindKey(((65, 2), Fault(~, (76))), Insert((65, 1), (66), ~))))'],
    ['different buckets retain prior keys', 'C',
        'ItemsOf (Lookup((65, 1), BindKey(((66, 2), Fault(~, (76))), Insert((65, 1), (67), ~))))'],
    ['repeated 255 leaves the complete key distinct', 'D',
        'ItemsOf (Lookup((255, 255, 67), ((67, (((67), Fault(~, (76))), ((255, 255, 67), (68)))))))'],
    ['253 uses the local initial after zero', 'E',
        'ItemsOf (Lookup((253, 97, 98, 0, 75), ((75, (((75), Fault(~, (76))), ((253, 97, 98, 0, 75), (69)))))))'],
    ['empty key', 'F',
        'ItemsOf (Lookup(~, Insert(~, (70), ~)))'],
    ['new row hides both faulty tails', 'G',
        'ItemsOf (Lookup((65, 1), BindKey(((65, 1), (71)), ((65, Fault(~, (76))) : Fault(~, (82))))))'],
    ['table precedes key', 82,
        'Seen (Lookup(Fault(~, (76)), Fault(~, (82))))'],
    ['a different bucket skips key suffix', 'N',
        'Seen (Lookup((65 : Fault(~, (76))), ((66, Fault(~, (82))))))'],
    ['bucket contents precede key suffix', 82,
        'Seen (Lookup((65 : Fault(~, (76))), ((65, Fault(~, (82))))))'],
    ['empty bucket skips key suffix', 'N',
        'Seen (Lookup((65 : Fault(~, (76))), ((65, ~))))'],
    ['after a miss inspect the tail before the skipped value', 82,
        'Seen (Lookup((65, 1), ((65, (((65, 2), Fault(~, (76))) : Fault(~, (82)))))))'],
]

const tests = '\n\nFault (0, _) => 65\n\nMain\n' +
    cases.map(([, , expr], tag) => `    (${tag} : _) => ${expr}\n`).join('')
for (const [name, compiler, rules] of [
    ['prior', prior, table(previous, true)],
    ['current', current, table(source, false)],
]) {
    const elf = build(compiler, rules + tests, name + ' table rules')
    for (const [tag, [label, expected]] of cases.entries()) {
        const fail = typeof expected === 'number'
        const result = run(elf, [tag])
        const id = name + ' ' + label
        assert.equal(result.status, Number(fail), id)
        assert.equal(result.marker, fail ? expected : -1, id)
        assert.deepEqual(result.output, Buffer.from(fail ? '' : expected), id)
    }
    console.log('PASS', name, cases.length, 'table observations')
}

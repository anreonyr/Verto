import assert from 'node:assert/strict'
// Apply the same smaller admission interval as Pressure.mjs, in memory.
export function frequentScans(elf) {
    const copy = Buffer.from(elf)
    const boot = elf.readUInt32LE(24) - elf.readUInt32LE(elf.readUInt32LE(32) + 16)
    const sites = []
    for (let i = boot; i + 8 <= elf.length; i += 4) {
        const lui = elf.readUInt32LE(i), add = elf.readUInt32LE(i + 4)
        if ((lui & 0xfffff07f) !== 0x80037 || (add & 0xfe00707f) !== 0x33) continue
        const reg = lui >>> 7 & 31
        if (reg === (add >>> 7 & 31) && reg === (add >>> 20 & 31)) sites.push(i)
    }
    assert.equal(sites.length, 1, 'admission interval')
    const [i] = sites
    copy.writeUInt32LE(0x1000 | (elf.readUInt32LE(i) & 4095), i)
    return copy
}


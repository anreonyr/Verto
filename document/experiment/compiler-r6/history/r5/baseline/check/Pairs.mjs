import assert from 'node:assert/strict'

// Called only for a surviving PairTag after a successful program.
// Both versions retain compact names in the high half of completed pair headers.
export function checkPair(peek,p,tag,heapBase,frontier,returned,id){
    assert.equal(peek(p),tag,id)
    const name=peek(p+4)
    assert.ok(!(name&1)&&name<2**23,id)
}

export function childAt(peek,p,off){
    return peek(p+off)+4294967296*peek(p+off+4)
}

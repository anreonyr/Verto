import assert from 'node:assert/strict'
import {build,run,prior,source} from './Offline.mjs'
// Compile a compact test guest from the actual rules, with small layouts
// that distinguish missing names, duplicate definitions and unequal columns.
const defs=source.slice(0,source.lastIndexOf('\nMain\n')).split('\n').slice(1).join('\n').replace(/\/\/[^\n]*/g,'').split(/(?=^[A-Za-z][A-Za-z0-9_]*(?: |$))/m)
const spec=`
Main
    (0) => ReadColumn Machine(Alphabet(CodeRange ~), ProbeRows(~, ~))
    (1) => ReadColumn Machine(Alphabet(CodeRange ~), ProbeRows((Ecall, Ecall), ~))
    (2) => ReadColumn Machine(Alphabet(CodeRange ~), ProbeRows(~, (Ecall, Ecall)))
    (3) => ReadMissing Machine(Alphabet(CodeRange ~), ProbeRows(~, ~))
    (4) => ReadAddressProbe Machine(Alphabet(CodeRange ~), ProbeRows(~, ~))
    (5) => ReadAddressProbe Machine(Alphabet(CodeRange ~), (Label(Boot), Ecall, Ecall))
    (6) => ReadAddressProbe Machine(Alphabet(CodeRange ~), (Label(Boot), Label(Boot), Ecall, Ecall))
    (7) => ReadAddressProbe Machine(Alphabet(CodeRange ~), Append(FlatMap(TwoWords, CodeRange ~), (Label(Boot))))
    (8) => ReadRole Machine(Alphabet(CodeRange ~), (Label(Boot), Ecall, Ecall))
    (10) => FirstBase Machine(Alphabet(CodeRange ~), ProbeRows(~, ~))
    (14) => FirstBase Machine(Alphabet(CodeRange ~), InReach ~)
    (11) => ShiftBase Machine(Alphabet(CodeRange ~), DistantRows ~)
    (12) => FirstBase Machine(Alphabet(CodeRange ~), DistantRows ~)
    (13) => LastBase Machine(Alphabet(CodeRange ~), DistantRows ~)
    (9) => ReadRole Machine(Alphabet(CodeRange ~), ProbeRows(~, ~))

ProbeRows (pairGap, delayGap) => Concat (
    (Label(Boot), Addi(First, Zero, 0), Addi(Return, ImageBase, 0))
    (Label(NilTag), Ecall, Label(NilTag, Inspect), Ecall)
    (Label(PairTag), Ecall)
    pairGap
    (Label(PairTag, Inspect), Ecall)
    (Label(AtomTag), Ecall, Label(AtomTag, Inspect), Ecall)
    (Label(DelayTag), Ecall)
    delayGap
    (Label(DelayTag, Inspect), Ecall)
)
InReach ~ => Concat (
    (Label(PairTag), Addi(PairTag, Zero, 0), Addi(Return, ImageBase, 0))
    FlatMap (TwoWords, DropOne DropOne CodeRange ~)
    (Ecall, Label(Boot), Ecall)
)
DistantRows ~ => Concat (
    (Label(PairTag), Addi(PairTag, Zero, 0), Addi(Return, ImageBase, 0))
    FlatMap (TwoWords, DropOne CodeRange ~)
    (Label(Boot), Ecall, Ecall)
    FlatMap (TwoWords, CodeRange ~)
    (Label(Exit))
)
DropOne (_ : rest) => rest
FirstBase (kit, _, _) => Assemble ((Jalr(Zero, Label(Boot))), kit)
ShiftBase (kit, _, _) => Assemble ((Jalr(Zero, Label(PairTag))), kit)
LastBase (kit, _, _) => Assemble ((Jalr(Zero, Label(Exit))), kit)
TwoWords _ => (Ecall, Ecall)
ReadColumn (kit, _, _) => Assemble ((Jalr(Return, First, Column(Inspect))), kit)
ReadRole (kit, _, _) => Assemble ((Ld(First, Zero, 0)), kit)
ReadMissing (kit, _, _) => Assemble ((Jalr(Zero, Zero, Label(Credit, Root))), kit)
ReadAddressProbe (kit, _, _) => Assemble ((Jalr(Zero, Zero, Label(Boot))), kit)
`
const needed=new Set(spec.match(/[A-Za-z][A-Za-z0-9_]*/g))
for(let n=-1;n!==needed.size;){
    n=needed.size
    for(const d of defs) if(needed.has(d.split(/[ \n]/)[0]))
        for(const w of d.match(/[A-Za-z][A-Za-z0-9_]*/g)) needed.add(w)
}
const src=source.split('\n')[0]+'\n'+defs.filter(d=>needed.has(d.split(/[ \n]/)[0])).join('')+spec
const guest=build(prior,src,'layout checks')
for(let i=0;i<15;i++){
    const r=run(guest,[i])
    const ok=[0,4,5,9,10,11,14].includes(i)
    console.log(i,'status',r.status,'output',r.output.length)
    assert.equal(r.status,ok?0:1)
    assert.equal(r.output.length,ok?4:0)
    if(i===14)assert.equal(r.output.readUInt32LE(0)>>20,2044)
}
console.log('PASS 15 layout checks, including invalid columns, absent and duplicate labels, range and unknown role')

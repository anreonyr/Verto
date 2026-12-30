import {build,source,prior,current,run,hash} from './Offline.mjs'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'

// Extract exactly the output rules. Replace only the producers of the
// individual words so that their forcing order becomes visible.
const previous=readFileSync(process.argv[2],'utf8')
assert.equal(hash(previous),'e459a90282015947a3a6e0b3d20ad902bd395c1c5c42526c001c40a799b07b44')
const wanted=new Set('Turn Reverse BoundValue Splice TargetAddress GuardJump WritePair JoinWords LinkedName Packet ResolveCode'.split(' '))
function rules(text){
    const defs=text.slice(text.indexOf('\n')+1).replace(/\/\/[^\n]*/g,'').split(/(?=^[A-Za-z][A-Za-z0-9_]*(?: |$))/m)
    const keep=defs.filter(d=>wanted.has(d.split(/[ \n]/)[0]))
    assert.equal(keep.length,wanted.size-1)
    return text.split('\n')[0]+'\n'+keep.join('\n')
}
const probes=`
Assemble (x, _) => x
Lookup (key, _) => key
PointerAt (x, _) => x
PositionOf (key, _) => key
MoveWord (key, _) => key
JumpTo (key, _, _, _) => key
WordFor (key, _) => key

Fault (0, _) => (88)
First (x : _) => (x)
EmptyTables ~ => (~, (~, ~), (~, ~, ~), (~, ~), ~)
Main
    (0) => Send ~
    (1) => Send (Literal((73,74,75,76,77,78,79,80)), Fetch((65,66,67,68),(69,70,71,72)))
    (2) => Send (Fault(~,(82)), Fault(~,(76)))
    (3) => Send (Fault(~,(76)), Fault(~,(82)))
    (4) => Send (Fault(~,(76)) : Fault(~,(82)))
    (5) => First Send (Fault(~,(82)), Literal((65,66,67,68,69,70,71,72)))
    (6) => First Send (Fetch(Fault(~,(76)), Fault(~,(82))))
    (7) => First Send (Fetch((65,66,67,68), Fault(~,(82))))
    (8) => First Send (Fetch((65,Fault(~,(76)),67,68), (69,70,71,72)))
    (9) => Send (Reloc((65,66,67,68), ~))
    (10) => Send (Literal((65,66,67,68,69,70,71,72)), WriteJump((73,74,75,76),(77,78,79,80), ~))
    (11) => Send (Literal(Missing ~, 9))
    (12) => Send (Literal(Present ~, 9))
    (13) => First Send (Literal((65,66,67,68 : Fault(~,(76)))))
    (14) => First Send (Fetch((Fault(~,(76)),66,67,68), Fault(~,(82))))
`
const expect=['','ABCDEFGHIJKLMNOP',76,82,82,'A',76,82,'A','ABCD\0\0\0\0','IJKLMNOPABCDEFGH',
    '\0\t\x01\x03\0\0\0\0','\0\t\x01\x03ABC\0',76,82]
function check(elf,text,old) {
    const end=old?`
Send rev => ResolveCode (rev, ~, EmptyTables ~, ~)
Missing ~ => Absent
Present ~ => Hit (((65,66,67), ~))
`:`
Send rev => ResolveCode (Reverse rev, ~ : EmptyTables ~)
Missing ~ => ~
Present ~ => (((65,66,67), ~))
`
    const guest=build(elf,rules(text)+probes+end,old?'prior output rules':'current output rules')
    return expect.map((x,i)=>{
        const {status,marker,output}=run(guest,[i])
        const result=[status,marker,output.toString('hex')]
        console.log(i,result)
        const target=typeof x==='number'?[1,x,'']:[0,-1,Buffer.from(x,'latin1').toString('hex')]
        assert.deepEqual(result,target,'output order '+i)
        return result
    })
}
assert.deepEqual(check(prior,previous,true),check(current,source,false))
console.log('PASS',expect.length,'output order probes for each compiler')

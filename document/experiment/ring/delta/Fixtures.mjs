import {readFileSync} from "node:fs"
import assert from "node:assert/strict"
import {extra} from './extra.mjs'
import {cases} from './cases.mjs'
import {moves} from './moves.mjs'
const after=readFileSync(process.argv[2],'utf8').replace(/\r\n/g,'\n')
const old=readFileSync('Verto-RING-10-Share.vt','utf8').replace(/\r\n/g,'\n')
const core=readFileSync('Rewrite.vt','utf8').replace(/\r\n/g,'\n').trim()
assert.equal(core.split('\n').filter(l=>l.trim()&&!l.startsWith('//')).length,21)
assert.ok(old.includes(core)&&after.includes(core))

function localCases(src){
const rows=[],checks=[],A='RefA(Arg)',T='RefB(Arg)',D='RefA(RefB(Arg))';
const atom=k=>'Constant(('+String(k).split('').map(x=>x.charCodeAt(0)).join(',')+'))';
const B=atom(66),C=atom(67);
const pair=(x,y)=>'Fork('+x+','+y+')', list=(...xs)=>xs.reduceRight((y,x)=>pair(x,y),'Nil');
const call=(k,x)=>'Jump(('+k+'),'+x+')',open=(k,x)=>'Open(Delay(('+k+'),'+x+'))';
const row=(k,t)=>rows.push('(('+k+'),'+t+')');
const env=(k,width,t)=>{
  if(!width)return t;
  const slots=width==1?'(Fork(Local(a),Nil),(b,c))':'(Fork(Local(a),Fork(Local(b),Nil)),(c))';
  return 'TakeBody (LoopRows('+slots+',('+k+'),((('+k+'),'+t+',~))))';
};
row(1,'Arg'); row(2,env(2,1,'Arg')); row(3,env(3,1,A)); row(4,env(4,2,'Arg')); row(5,'Reject');
const reject=c=>open(5,list('Nil',list(atom(c))));
function add(name,n,body,want,fault=null){
  const k=80+checks.length,id=32+checks.length,next=call(id+1,'Arg');
  rows.push('('+(id===32?'entry':'('+id+')')+',Decide(CompareTree('+A+','+atom(id)+'),'+call(k,T)+','+next+'))');
  row(k,env(k,n,body));
  checks.push({name,input:[id,65,...(n==2?[68]:[])],output:[...want].map(c=>c.charCodeAt(0)),status:fault==null?0:1,marker:fault});
}
add('Plain',0,'Arg','A');
for(const n of [1,2]){
 const expected=n===1?'A':'AD';
 add('Local'+n,n,'Arg',expected);
 add('Call'+n,n,pair(A,call(2,list(B))),'AB');
 add('WideCall'+n,n,pair(A,call(4,list(B,C))),'ABC');
 add('Seal'+n,n,pair(A,call(1,pair(B,call(2,list(C))))),'ABC');
 add('Shared'+n,n,pair(A,open(3,list(list(B)))),'AB');
 add('Published'+n,n,pair(A,open(2,list(B))),'AB');
 add('WideForce'+n,n,pair(A,open(4,list(B,C))),'ABC');
 add('AfterTest'+n,n,'Decide(CompareTree('+open(2,list(B))+','+open(3,list(list(B)))+'),Arg,Reject)',expected);
 add('DiscardFault'+n,n,'RefB('+pair('Delay((5),Nil)','Arg')+')',expected);
 add('LeftFault'+n,n,'Decide(CompareTree('+reject(76)+','+reject(82)+'),Arg,Reject)','',76);
 add('RightFault'+n,n,'Decide(CompareTree('+open(2,list(B))+','+reject(82)+'),Arg,Reject)','',82);
}
add('WideRestore',2,pair(D,call(4,list(B,C))),'DBC');
add('WideSeal',2,pair(D,call(1,pair(B,call(4,list(C,B))))),'DBCB');
add('WideShare',2,pair(D,open(3,list(list(B)))),'DB');
add('WidePublish',2,pair(D,open(4,list(B,C))),'DBC');
row(32+checks.length,'Reject');
const before='Build ((entry,rules)) => LinkImage (entry,Native(Binary(entry,rules)),Alphabet(Bytes ~))';
if(src.split(before).length!=2)throw Error('Build entry');
const fragment='Build ((entry,_)) => LinkImage (entry,Blocks(CaseRows(entry,PacketIndex(Bytes ~,(........))),~),Alphabet(Bytes ~))\nTakeBody (((_,term,_))) => term\nCaseRows (entry,(a,b,c : _)) => (\n    '+rows.join('\n    ')+'\n)';
return {source:src.replace(before,fragment),checks,fragment};
}


const groups=[]
for(const make of [localCases,extra,cases,moves]){
 const {source,checks}=make(after)
 groups.push({name:make.name,source,checks,fixture:true})
}
const adapt = s=>s.replace("Jump(~,Fork(Open(3),Open(4)))","CompareTree(Open(3),Open(4))").replace("Jump((254),Fork(Leaves(3),Leaves(4)))","CompareForm(Leaves(3),Leaves(4))").replace("PairTest(Arg),Open(RefA(RefB(Arg))),Open(RefB(RefB(Arg)))","PairTest(Arg),Open(RefA(Arg)),Open(RefB(Arg))")
{
const py = readFileSync("run.py","utf8").replace(/\r\n/g,"\n")
const section = name => py.split(name+' = b"""')[1].split('"""')[0]
const first = Object.fromEntries([...py.split('first = {')[1].split('}')[0].matchAll(/(\d+): '(.)'/g)].map(([,id,k])=>[id,k.charCodeAt(0)]))
const checks = []
for(let id=0;id<section("PROBES").split("\nMain (").length-1;id++){
 const err=!!first[id]||[9,10,24,75,123,124].includes(id)
 checks.push({name:id,input:[id],status:+err,output:err?[]:[89],marker:first[id]??null})
}
assert.equal(checks.length,132)
for (const name of ["SPECIALIZED","BY_KEYS"]){
 const rules = after.split("\nMain\n")[0]+section(name)+section("REST")+section("PROBES")+section("SPINES")

 groups.push({name,source:adapt(rules),checks,fixture:false})
}
}
console.log(JSON.stringify(groups))

// Build only the backend rows under test. Expected bytes are derived from
// the supplied arguments and ordinary list concatenation, never from a guest.
export function cases(src) {
  const rows = [], checks = []
  const atom = n => 'Constant((' + [...String(n)].map(c=>c.charCodeAt(0)).join(',') + '))'
  const pair = (a,b) => 'Fork(' + a + ',' + b + ')'
  const list = (...xs) => xs.reduceRight((b,a) => pair(a,b),'Nil')
  const call = (k,a) => 'Jump((' + k + '),' + a + ')'
  const later = (k,a) => 'Delay((' + k + '),' + a + ')'
  const open = a => 'Open(' + a + ')'
  const force = (k,a) => open(later(k,a))
  const left = a => 'RefA(' + a + ')', right = a => 'RefB(' + a + ')'
  const eq = (a,b) => 'CompareTree(' + a + ',' + b + ')'
  const choose = (t,y,n='Reject') => 'Decide(' + t + ',' + y + ',' + n + ')'
  const row = (n,v) => rows.push('((' + n + '),' + v + ')')
  const A = left('Arg'), D = left(right('Arg')), E = left(right(right('Arg')))
  const B = atom(66), C = atom(67), X = atom(88)
  function locals(k,width,body) {
    if (!width) return body
    const names = ['a','b','c','d','e']
    const shape = list(...names.slice(0,width).map(n=>'Local('+n+')'))
    const free = '(' + names.slice(width).join(',') + ')'
    return 'TakeUse(LoopRows((' + shape + ',' + free + '),(' + k + '),(((' + k + '),' + body + ',~))))'
  }
  function add(name,n,body,want,fault=null) {
    const id = 20 + checks.length, k = 140 + checks.length
    if (k >= 254 || id >= 139) throw Error('case label collision')
    const entry = id === 20 ? 'entry' : '('+id+')'
    rows.push('('+entry+','+choose(eq(A,atom(id)),call(k,right('Arg')),call(id+1,'Arg'))+')')
    row(k,locals(k,n,body))
    checks.push({name,input:[id,65,68,69,70].slice(0,n ? n+1 : 5),
      output:[...want].map(c=>c.charCodeAt(0)),status:fault==null?0:1,marker:fault})
  }
  // 1 returns the entire input, 2 returns its head, 3 fails if opened.
  row(1,'Arg')
  row(2,A)
  row(3,'Reject')
  row(4,locals(4,3,list(E,D,A)))
  row(5,list(X))
  row(6,choose(eq(open(A),list(B,C)),list(left(open(A)),left(right(open(A))),left(open(A)))))
  row(7,list(left(left('Arg')),left(right('Arg')),left(left('Arg'))))
  row(8,choose(eq(open(A),B),list(open(A),open(A)),call(5,'Arg')))
  const fail = n => later(3,list('Nil',list(atom(n))))
  const L = open(fail(76)), R = open(fail(82))
  // Cross two independent operands, including deferred and already forced
  // references. An identity call keeps the pair in value position.
  const heads = [
    [A,'A'], [E,'E'], [B,'B'], [call(2,list(C)),'C'],
    [force(2,list(X)),'X'], [later(2,list(D)),'D'], [left(call(4,list(B,C,X))),'X']
  ]
  const tails = [
    ['Arg','ADEF'], [right('Arg'),'DEF'], [right(right('Arg')),'EF'], ['Nil',''],
    [list(B),'B'], [call(4,list(B,C,X)),'XCB'], [force(4,list(X,B,C)),'CBX'],
    [later(1,list(E,D)),'ED']
  ]
  heads.forEach(([h,x],i)=>tails.forEach(([t,y],j)=>{
    add('Source'+i+'To'+j,0,call(1,pair(h,t)),x+y)
  }))
  for(const n of [1,2,3,4]){
    const last = [null,A,D,E,left(right(right(right('Arg'))))][n]
    const letter = 'ADEF'[n-1]
    add('RepeatAcrossTails'+n,n,list(last,B,last,call(2,list(C)),last),letter+'B'+letter+'C'+letter)
    add('SharedByTwoPairs'+n,n,call(7,pair(list(last,X),list(last,B))),letter.repeat(3))
    add('NestedDeferred'+n,n,list(last,force(2,list(last)),later(2,list(last)),last),letter.repeat(4))
    add('AcrossBothBranches'+n,n,choose(eq(force(2,list(B)),B),list(last,last)) ,letter+letter)
    add('UseAfterTwoCalls'+n,n,pair(call(2,list(X)),pair(force(2,list(B)),list(last,last))),'XB'+letter+letter)
    add('NestedFirstFail'+n,n,choose(eq(call(1,list(L,last)),force(1,list(R,last))),list(last)),'',76)
    add('SecondFail'+n,n,choose(eq(call(1,list(last)),force(1,list(R,last))),list(last)),'',82)
    add('NeverOpenSuffix'+n,n,list(left(pair(last,fail(82))),last),letter+letter)
  }
  add('SameRootAsBoth',0,call(7,pair('Arg','Arg')),'AAA')
  add('SameDelayedRootTwice',0,call(6,list(later(1,list(B,C)))),'BCB')
  add('SharedByteThroughBranch',0,call(8,list(later(2,list(B)))),'BB')
  add('SharedByteMiss',0,call(8,list(later(2,list(C)))),'X')
  add('SkipFailedArm',0,choose(eq(A,B),list(L),call(5,'Arg')),'X')
  add('NoLaterRetry',0,choose(eq(A,atom(65)),list(L),call(5,'Arg')),'',76)
  add('DiscardLeftFault',0,right(pair(fail(76),list(X))),'X')
  add('DiscardNestedFaults',0,call(2,pair(list(B),pair(fail(76),fail(82)))),'B')
  add('ForceNestedLeft',0,call(1,pair(force(2,list(L)),call(2,list(R)))),'',76)
  add('ForceNestedRight',0,call(1,pair(fail(76),call(2,list(R)))),'',82)
  for(const c of [0,1,65,127,128,255]){
    const byte = String.fromCharCode(c)
    add('FixedEmpty'+c,0,call(1,list(atom(c))),byte)
    add('FixedThenOrdinary'+c,0,call(7,pair(list(atom(c)),list(A,atom(c)))),byte+'A'+byte)
  }
  row(20+checks.length,'Reject')
  const old = 'Build ((entry,rules)) => LinkImage (entry,Native(Binary(entry,rules)),Alphabet(Bytes ~))'
  if(src.split(old).length!==2)throw Error('missing unique Build rule')
  const fragment = 'Build ((entry,_)) => LinkImage (entry,Blocks(UseRows(entry,PacketIndex(Bytes ~,(........))),~),Alphabet(Bytes ~))\nTakeUse (((_,term,_))) => term\nUseRows (entry,(a,b,c,d,e : _)) => (\n    '+rows.join('\n    ')+'\n)'
  return {source:src.replace(old,fragment),checks,fragment}
}

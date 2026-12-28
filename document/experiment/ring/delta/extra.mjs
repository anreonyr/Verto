// Synthetic backend rows bypass front-end reductions. The guest is generated
// entirely by the compiler under test, including loop entry and exit packets.
export function extra(src) {
  const rows = [], checks = []
  const atom = n => 'Constant((' + [...String(n)].map(c => c.charCodeAt(0)).join(',') + '))'
  const pair = (x,y) => 'Fork(' + x + ',' + y + ')'
  const list = (...xs) => xs.reduceRight((y,x) => pair(x,y),'Nil')
  const call = (k,x) => 'Jump((' + k + '),' + x + ')'
  const suspend = (k,x) => 'Delay((' + k + '),' + x + ')'
  const force = x => 'Open(' + x + ')'
  const open = (k,x) => force(suspend(k,x))
  const left = x => 'RefA(' + x + ')'
  const right = x => 'RefB(' + x + ')'
  const equal = (x,y) => 'CompareTree(' + x + ',' + y + ')'
  const guard = (test,x) => 'Decide(' + test + ',' + x + ',Reject)'
  const row = (k,x) => rows.push('((' + k + '),' + x + ')')
  const env = (k,n,x) => {
    if (!n) return x
    const shape = list(...['Local(a)','Local(b)','Local(c)'].slice(0,n))
    const free = ['','(b,c,d)','(c,d)','(d)'][n]
    return 'TakeRange(LoopRows((' + shape + ',' + free + '),(' + k + '),(((' + k + '),' + x + ',~))))'
  }
  const A = left('Arg'), D = left(right('Arg')), E = left(right(right('Arg')))
  const B = atom(66), C = atom(67), X = atom(88)
  const fault = c => suspend(5,list('Nil',list(atom(c))))
  const L = force(fault(76)), R = force(fault(82))
  function add(name,n,body,want,faultCode = null) {
    const id = 32 + checks.length, k = 110 + checks.length
    const branch = id === 32 ? 'entry' : '(' + id + ')'
    rows.push('(' + branch + ',Decide(' + equal(A,atom(id)) + ',' + call(k,right('Arg')) + ',' + call(id+1,'Arg') + '))')
    row(k,env(k,n,body))
    checks.push({name,input:[id,65,68,69].slice(0,n ? n+1 : 4),
      output:[...want].map(c=>c.charCodeAt(0)),status:faultCode == null ? 0 : 1,marker:faultCode})
  }
  row(1,'Arg')
  row(2,env(2,1,A))
  row(3,env(3,2,'Arg'))
  row(4,env(4,3,list(E,D,A)))
  row(5,'Reject')
  row(6,guard(equal(force(A),list(B,C)),force(A)))
  row(7,list(force(A),force(A)))
  row(8,left(force(A)))
  row(9,call(1,pair(X,call(3,list(B,C)))))
  // A return to a private, already reserved result may nest another private
  // result. The inner operation must not overwrite the outer head or link.
  const inner = call(4,list(B,C,X))
  const nested = pair(B,call(1,pair(C,inner)))
  add('TailCall',0,call(1,nested),'BCXCB')
  add('TailOpen',0,open(1,nested),'BCXCB')
  add('TailCallOpen',0,call(1,open(1,nested)),'BCXCB')
  add('TailOpenCall',0,open(1,call(1,nested)),'BCXCB')
  add('TailForcedPrivate',0,call(1,pair(A,open(9,'Nil'))),'AXBC')
  add('NestedDelayDiscards',0,open(1,right(pair(fault(76),call(3,list(B,C))))),'BC')
  add('EarlyFailureBeforeTail',0,call(1,pair(L,call(1,R))),'',76)
  add('DelayedHeadBeforeTail',0,call(1,pair(fault(76),call(1,R))),'',82)
  add('FaultWhileOpening',0,open(1,pair(L,open(1,R))),'',76)
  // Two reads of the same delayed root after publication, including a root
  // whose result is a shared byte. Dropping the delayed cell is unsafe here.
  add('SharedPublishedPair',0,call(6,list(suspend(3,list(B,C)))),'BC')
  add('SharedReturnedByte',0,call(7,list(suspend(2,list(B)))),'BB')
  add('IgnorePublishedTail',0,list(call(8,list(suspend(1,pair(B,fault(76)))))),'B')
  for (const width of [1,2,3]) {
    const last = [null,A,D,E][width]
    const letter = 'ADE'[width-1], expected = 'ADE'.slice(0,width)
    add('LastAfterNested'+width,width,pair(last,call(1,nested)),letter+'BCXCB')
    add('LastAfterOpen'+width,width,pair(last,open(1,nested)),letter+'BCXCB')
    add('LastAfterSeal'+width,width,pair(last,call(9,'Nil')),letter+'XBC')
    add('LastAfterDemand'+width,width,pair(last,open(4,list(B,C,X))),letter+'XCB')
    add('CaptureAfterCall'+width,width,pair(call(2,list(B)),suspend(1,'Arg')),'B'+expected)
    add('CaptureAfterOpen'+width,width,pair(open(2,list(B)),suspend(1,'Arg')),'B'+expected)
    add('HoldAcrossTest'+width,width,guard(equal(open(2,list(B)),call(2,list(B))),'Arg'),expected)
    add('EarlyFailure'+width,width,guard(equal(L,R),'Arg'),'',76)
    add('LaterFailure'+width,width,guard(equal(open(2,list(B)),R),'Arg'),'',82)
    add('DiscardedDelay'+width,width,open(1,right(pair(fault(76),'Arg'))),expected)
  }
  row(32+checks.length,'Reject')
  const original = 'Build ((entry,rules)) => LinkImage (entry,Native(Binary(entry,rules)),Alphabet(Bytes ~))'
  if (src.split(original).length !== 2) throw Error('Expected one Build rule')
  const fragment = 'Build ((entry,_)) => LinkImage (entry,Blocks(RangeRows(entry,PacketIndex(Bytes ~,(........))),~),Alphabet(Bytes ~))\nTakeRange (((_,term,_))) => term\nRangeRows (entry,(a,b,c,d : _)) => (\n    ' + rows.join('\n    ') + '\n)'
  return {source:src.replace(original,fragment), checks, fragment}
}

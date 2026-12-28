// Every test enters a genuine LoopStart. Its empty-counter check returns
// the final values, while failure dispatches to a second LoopRow containing
// Delay(self,...). The compiler must derive the parallel back-edge moves.
export function moves(src) {
  const keys = ['a','b','c','d','e','f','g','h']
  const rows = [], loops = [], checks = []
  const atom = c => 'Constant((' + [...String(typeof c==='number' ? c : c.charCodeAt(0))].map(x=>x.charCodeAt(0)).join(',') + '))'
  const pair = (a,b) => 'Fork('+a+','+b+')'
  const list = (...xs) => xs.reduceRight((b,a)=>pair(a,b),'Nil')
  const call = (k,x) => 'Jump(('+k+'),'+x+')'
  const delay = (k,x) => 'Delay(('+k+'),'+x+')'
  const open = x => 'Open('+x+')'
  const left = x => 'RefA('+x+')'
  const right = x => 'RefB('+x+')'
  const nth = (x,k) => k===0 ? left(x) : nth(right(x),k-1)
  const decide = (t,y,n) => 'Decide('+t+','+y+','+n+')'
  const characters = s => [...s].map(c=>c.charCodeAt(0))
  const fail = c => delay(2,list('Nil',list(atom(c))))
  const localView = width => '('+list(...keys.slice(0,width).map(c=>'Local('+c+')'))+',('+keys.slice(width).join(',')+'))'
  const defaultDepths = [0,1,2,3,5,8,31,257]
  // Inputs are lists of distinct bytes. A pure JavaScript step always reads
  // a snapshot. Nested positions are modeled as two-character strings.
  function add(name,initial,transition,oracle,options={}) {
    const id = 16+loops.length, k = 100+2*loops.length
    if(id+1>=100 || k+1>=254)throw Error('move labels overlap')
    const width = initial.length+1, first = options.counterFirst===true
    if (width>=keys.length) throw Error('missing packet index')
    const values = initial.map((_,i)=>nth('Arg',i+Number(first)))
    const counter = nth('Arg',first?0:width-1)
    const arrange = (vs,c) => first ? list(c,...vs) : list(...vs,c)
    const seed = initial.map(v=>v.length===1 ? atom(v) : list(...[...v].map(atom)))
    const begin = arrange(seed,right('Arg'))
    const next = arrange(transition(values,counter),right(counter))
    const result = options.finish ? options.finish(values) : list(...values)
    const label = id===16 ? 'entry' : '('+id+')'
    const match = 'CompareTree('+left('Arg')+','+atom(id)+')'
    rows.push('('+label+','+decide(match,call(k,begin),call(id+1,'Arg'))+')')
    const guard = decide(open(counter),result,call(k+1,'Arg'))
    const branch = '(('+k+'),'+guard+',~),('+'('+ (k+1) +'),'+delay(k,next)+',~)'
    loops.push('LoopRows('+localView(width)+',('+k+'),('+branch+'))')
    for(const n of options.depths ?? defaultDepths) {
      const feed = Array.from({length:n},(_,i)=>'KLMNOPQ'[i%7])
      const marker = n===0 ? null : options.fault ?? null
      let v = initial.slice()
      if (marker===null)for (const c of feed) v = oracle(v.slice(),c)
      const want = marker===null ? (options.result ? options.result(v) : v.join('')) : ''
      checks.push({name:name+'-'+n,input:[id,...characters(feed.join(''))],output:characters(want),status:marker===null ? 0 : 1,marker})
    }
  }
  function mapping(name,indices,counterFirst=false) {
    const select = v => indices.map(i=>v[i])
    add(name,[...'ABCDEF'.slice(0,indices.length)],select,select,{counterFirst})
  }
  mapping('Unchanged',[0,1,2])
  mapping('Exchange',[1,0])
  mapping('Rotate',[1,2,0])
  mapping('RotateInverse',[2,0,1],true)
  mapping('SixCycle',[1,2,3,4,5,0])
  mapping('SeparateCycles',[1,0,3,4,2,5],true)
  mapping('ThreeSwaps',[1,0,3,2,5,4])
  mapping('FanOut',[1,1,1,1])
  mapping('SplitThenRotate',[1,2,0,0,2,3])
  mapping('CycleWithTwoReaders',[1,0,0,2,3],true)
  mapping('CycleAndDead',[1,0,2,2,2,4])
  mapping('ReverseChain',[0,0,1,2,3,4],true)
  add('ShiftReadOldCounter',[...'ABC'],(v,c)=>[v[1],v[2],left(c)],(v,c)=>[v[1],v[2],c],{counterFirst:true})
  add('ReplaceWithConstant',[...'ABC'],v=>[atom('Z'),v[0],v[1]],v=>['Z',v[0],v[1]])
  add('LastReadAfterCall',[...'ABC'],v=>[v[1],call(4,list(v[1],v[2])),v[0]],v=>[v[1],v[2],v[0]])
  add('FirstWriteIsCall',[...'ABC'],v=>[call(4,list(v[2],v[1])),v[2],v[0]],v=>[v[1],v[2],v[0]],{counterFirst:true})
  add('ForceThenReadTwice',[...'ABCD'],v=>[open(delay(4,list(v[2],v[1]))),v[2],v[0],v[0]],v=>[v[1],v[2],v[0],v[0]])
  add('CapturedOldValue',[...'ABC'],v=>[v[1],v[2],delay(1,v[0])],v=>[v[1],v[2],v[0]])
  add('CapturedTwice',[...'ABC'],v=>[v[1],delay(1,v[0]),delay(1,v[0])],v=>[v[1],v[0],v[0]],{counterFirst:true})
  add('NestedCapture',[...'ABC'],v=>[v[1],v[2],delay(4,list(v[2],v[0]))],v=>[v[1],v[2],v[0]])
  const flatten = xs => list(...xs.flatMap(x=>[nth(x,0),nth(x,1)]))
  add('NestedPairCycle',['AB','CD','EF'],v=>[list(nth(v[1],1),nth(v[1],0)),v[2],v[0]],
    v=>[v[1][1]+v[1][0],v[2],v[0]],{finish:flatten})
  add('NestedFanOut',['AB','CD','EF'],v=>[v[1],list(nth(v[0],1),nth(v[2],0)),list(nth(v[0],0),nth(v[0],1))],
    v=>[v[1],v[0][1]+v[2][0],v[0]],{finish:flatten,counterFirst:true})
  add('NestedTailAcrossDemand',['AB','CD'],v=>[open(delay(1,v[1])),list(nth(v[0],1),nth(v[0],0))],
    v=>[v[1],v[0][1]+v[0][0]],{finish:flatten})
  const L=fail('L'), R=fail('R')
  add('FirstFault',[...'ABC'],v=>[open(L),open(R),v[0]],v=>v,{fault:76,depths:[0,1,3]})
  add('DelayedLeftFault',[...'ABC'],v=>[L,open(R),v[0]],v=>v,{fault:82,depths:[0,1,3]})
  add('FirstCallFault',[...'ABC'],v=>[call(1,L),open(R),v[0]],v=>v,{fault:76,depths:[0,1,3]})
  add('OverwrittenFault',[...'ABC'],v=>[L,v[2],v[1]],v=>['!',v[2],v[1]],{finish:v=>list(v[1],v[2]),result:v=>v.slice(1).join('')})
  rows.push('(('+(16+loops.length)+'),Reject)','((1),Arg)','((2),Reject)')
  const caller = 'MoveTerm(LoopRows('+localView(2)+',(4),(((4),'+nth('Arg',1)+',~))))'
  rows.push('((4),'+caller+')')
  const blocks = loops.reduceRight((tail,l)=>'MoveSteps('+l+','+tail+')','~')
  const old = 'Build ((entry,rules)) => LinkImage (entry,Native(Binary(entry,rules)),Alphabet(Bytes ~))'
  if(src.split(old).length!==2)throw Error('missing unique Build rule')
  const fragment = 'Build ((entry,_)) => LinkImage (entry,Blocks(MoveCases(entry,PacketIndex(Bytes ~,(........))),~),Alphabet(Bytes ~))\nMoveTerm (((_,term,_))) => term\nMoveSteps (((k,t,_),(j,u,_)),more) => ((k,t),(j,u) : more)\nMoveCases (entry,('+keys.join(',')+' : _)) => Cat((\n    '+rows.join('\n    ')+'\n),'+blocks+')'
  return {source:src.replace(old,fragment),checks,fragment}
}

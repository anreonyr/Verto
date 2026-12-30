// One extra node between the two aliases of x removes the direct
// ancestry of the two endpoints in the reader that reaches x second.
// Force allocation and suspension while all the missing edges are live.
// The other family has a waiting reader on each side of the comparison.
export function program(both,flip){
    const a='(x : Gate (m,76))', b='(z : Gate (m,82))'
    const pair=flip?[b,a].join(','):[a,b].join(',')
    return both?`
Main (m,i : xs) => Build (xs,(66 : 84),(i : 84),~,m)
Build
    (~,x,z,ds,m) => Outer ((x,Waiting (ds,Second (x,z,ds,m))),~,~)
    ((d : xs),x,z,ds,m) => Build (xs,((x : d) : x),((z : d) : z),(d : ds),m)
Second (x,z,ds,m) => Echo ((z,Waiting (ds,Probe (x,z,m))),~,~)
Waiting
    (~,x) => x
    ((d : ds),x) => ((Waiting (ds,x) : d) : Fault (~,(90)))
Probe (x,z,m) => Echo ((${pair}),~,~)
Gate
    (1,n) => Fault (~,(n))
    _ => 88
Echo
    @(x,x) => 69
    _ => 70
Fault (0,_) => 90
Outer
    @(x,x) => (89)
    _ => (78)
`:`
Main (m,i : input) => Split (input,~,m,i)
Split
    ((0 : fuel),xs,m,i) => Build (xs,(66 : 84),(Wait (fuel,i,m,~) : 84),~,m)
    ((x : input),xs,m,i) => Split (input,(x : xs),m,i)
Wait
    (~,_,2,_) => Fault (~,(83))
    (~,i,_,buf) => Pick (buf,i)
    ((x : xs),i,m,buf) => Wait (xs,i,m,(x : buf))
Pick
    (~,i) => i
    ((_ : xs),i) => Pick (xs,i)
Build
    (~,x,z,ds,m) => Same ((x,Waiting (ds,Probe (x,z,m))),~,~)
    ((d : xs),x,z,ds,m) => Next (xs,x,z,(x : d),(d : ds),m)
Next (xs,x,z,w,ds,m) => Build (xs,(w : (94 : x)),(w : (94 : z)),ds,m)
Waiting
    (~,x) => x
    ((d : ds),x) => ((Waiting (ds,x) : d) : Fault (~,(90)))
Probe (x,z,m) => Echo ((${pair}),~,~)
Gate
    (1,n) => Fault (~,(n))
    _ => 88
Echo
    @(x,x) => 69
    _ => 70
Fault (0,_) => 90
Same
    @(x,x) => (89)
    _ => (78)
`
}
// Two separate shared trees are checked, checked again in reverse order
// and revisited after a delay starts another comparison. A third tree
// can disagree even though it has one of those two as a completed peer.
// Neither identity nor a previously equal prefix permits skipping a fault.
export const repeated=`
Main
    (1,m,i,j : xs) => Grow (xs,(Gate (m,1,76,66) : 84),(Gate (m,2,82,i) : 84),(Gate (m,3,87,j) : 84),m)
    (2,m : xs) => Round (xs,m,~)
Grow
    ((d : xs),x,z,w,m) => Grow (xs,((x : d) : x),((z : d) : z),((w : d) : w),m)
    (~,x,z,w,m) => Outer (((x : (z : (Probe (x,z,w,m) : Gate (m,7,89,91)))),(z : (x : (66 : Gate (m,7,90,91))))),~,~)
Probe (x,z,w,m) => Inner (((x : (x : (z : Gate (m,4,81,84)))),(z : (w : (w : Gate (m,4,83,84))))),m,~)
Inner
    row :: @(x,x) => Again row
    _ => 67
Again (_,m,_) => Self ((Gate (m,5,77,66) : Gate (m,6,78,84)),m)
Self (x,m) => Identity ((x,x),m,~)
Identity
    @(x,x) => 66
    _ => 67
Outer
    @(x,x) => (89)
    _ => (78)
Gate
    (1,1,n,_) => Fault (~,(n))
    (2,2,n,_) => Fault (~,(n))
    (3,3,n,_) => Fault (~,(n))
    (4,4,n,_) => Fault (~,(n))
    (5,5,n,_) => Fault (~,(n))
    (6,6,n,_) => Fault (~,(n))
    (7,7,n,_) => Fault (~,(n))
    (_,_,_,x) => x
Fault (0,_) => 90

Round
    (~,_,out) => out
    ((d : xs),m,out) => New ((66 : 84),(d : 84),xs,m,out)
New (x,z,xs,m,out) => Judge (((x : (x : Gate (m,1,88,82))),(z : (z : Gate (m,1,86,82)))),xs,(m,out))
Judge
    row :: @(x,x) => Yes row
    (_,xs,(m,out)) => Round (xs,m,(78 : out))
Yes (_,xs,(m,out)) => Round (xs,m,(89 : out))
`

// Equal operands recur in reverse after n intervening pair comparisons.
export function between(n){
    const gaps=Array.from({length:n},(_,i)=>'(d : '+(70+i)+')')
    const side=(a,b)=> [a,...gaps].reduceRight((tail,x)=>'('+x+' : '+tail+')',b)
    return `
Main (d : xs) => Build (xs,d,(Gate d : 84),(d : 84))
Build
    (~,d,x,z) => Test ((${side('x','z')},${side('z','x')}),~,~)
    ((h : xs),d,x,z) => Build (xs,d,(h : x),(h : z))
Gate
    0 => Fault (~,(83))
    x => x
Fault (0,_) => 90
Test
    @(x,x) => (89)
    _ => (78)
`
}

// First compare x:y, then visit independent pairs before the same
// endpoints return in reverse. Add a third operand z and test it against
// both peers. Every delayed failure has a distinct left/right marker.
export const lifetime=`
Main
    (1,m,i,j : xs) => Split (xs,~,m,i,j)
    (2,m : xs) => Round (xs,(Gate (m,1,76,66) : 84),(Gate (m,2,82,66) : 84),m,~)
Split
    ((0 : rest),ds,m,i,j) => Build (ds,rest,m,(Gate (m,1,76,66) : 84),(Gate (m,2,82,i) : 84),(Gate (m,3,87,j) : 84))
    ((h : xs),ds,m,i,j) => Split (xs,(h : ds),m,i,j)
Build
    ((h : xs),gs,m,x,y,z) => Build (xs,gs,m,(h : x),(h : y),(h : z))
    (~,gs,m,x,y,z) => Compare (((x : Across (gs,(y : (y : (z : (z : (x : Gate (m,4,71,88)))))))),(y : Across (gs,(x : (z : (x : (y : (y : Gate (m,4,72,88))))))))),~,~)
Across
    (~,tail) => tail
    ((h : gs),tail) => ((h : 73) : Across (gs,tail))
Compare
    @(x,x) => (89)
    _ => (78)
Gate
    (1,1,n,_) => Fault (~,(n))
    (2,2,n,_) => Fault (~,(n))
    (3,3,n,_) => Fault (~,(n))
    (4,4,n,_) => Fault (~,(n))
    (_,_,_,v) => v
Fault (0,_) => 90

Round
    (~,x,z,m,out) => Finish (((x : Gate (m,4,71,88)),(z : Gate (m,4,72,88))),out,~)
    ((d : xs),x,z,m,out) => Third (xs,x,z,(Mark d : 84),m,out)
Third (xs,x,z,y,m,out) => Judge (((x : y),(y : z)),(xs,x,z,m),out)
Judge
    row :: @(x,x) => Yes row
    (_,args,out) => Again (args,(78 : out))
Yes (_,args,out) => Again (args,(89 : out))
Again ((xs,x,z,m),out) => Round (xs,x,z,m,out)
Mark
    68 => Fault (~,(83))
    d => d
Finish
    row :: @(x,x) => Answer row
    _ => Fault (~,(90))
Answer (_,out,_) => out
`

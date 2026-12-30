// Each letter gives the edge to follow from the outside in. The other
// child is delayed too, so the reader suspends before and after a crossing.
const wrap=(x,path)=>[...path].reduceRight((p,d,j)=>d==='H'
    ? '('+p+' : Hold '+(40+j)+')'
    : '(Hold '+(40+j)+' : '+p+')',x)
const pair=(a,b,flip)=>flip?[b,a]:[a,b]
function program({path,outer,inner,flip,swap,third,both}){
    const [a,b]=pair(wrap('p',outer),wrap(wrap('Probe (p,xs,i,m)',path),outer),flip)
    const middle=both?'Last (p,q,xs)':third?'Middle (p,xs,i)':'Build (xs,i)'
    const [l,r]=pair(wrap(both?'q':'p',inner),wrap(wrap(middle,path),inner),swap)
    // The same subtree has different predecessors at each depth. Middle
    // opens yet another comparison before the first two can finish.
    return `
Main (m,i : xs) => Outer (${wrap('Build (xs,66)',path)},xs,i,m)
Outer (p,xs,i,m) => Check (((${a} : Gate (m,1,77)),(${b} : Gate (m,1,78))),p,~)
Check
    row :: @(x,x) => Yes row
    row => No row
Yes (_,p,_) => Flat (89,p,p)
No (_,p,_) => Flat (78,p,p)
Flat #xs => xs
${both?`Probe (p,xs,i,m) => Nested (p,${wrap('Build (xs,i)',path)},xs,m)
Last (p,q,xs) => Echo (((p : 95),(q : 95)),xs,~)
Nested (p,q,xs,m)`:'Probe (p,xs,i,m)'} => Echo (((${l} : Gate (m,2,76)),(${r} : Gate (m,2,82))),xs,~)
Gate
    (1,1,x) => Fault (~,(x))
    (2,2,x) => Fault (~,(x))
    _ => 91
Fault (0,_) => 90
${third?`Middle (p,xs,i) => Echo (((${wrap('Build (xs,i)',path)} : 81),(p : 81)),xs,~)`:''}
Echo
    row :: @(x,x) => Done row
    _ => 70
Done (_,xs,_) => Build (xs,66)
Build
    (~,p) => p
    ((x : xs),p) => Build (xs,(p : Hold x))
Hold x => x
`
}
// Independently enumerate the leaves in output order. Every T supplies a
// prefix leaf. Every H supplies a suffix leaf in reverse nesting order.
function leaves(path,xs){
    const pre=[],post=[]
    for(let j=0;j<path.length;j++) (path[j]==='T'?pre:post).push(40+j)
    return [...pre,66,...xs,...post.reverse()]
}
const spec={path:'HTTHTHT',outer:'HHT',inner:'T',flip:false,swap:true,both:true}
const base=program(spec)
const cases=[
    ['root',base.replace('((p : 95),(q : 95))','(p,q)')],
    ['direct',base],
    ['local',base.replace('Echo (((p : 95),(q : 95)),xs,~)',`Deep (((p : 95),(q : 95)),(xs,(93 : xs)),xs)
Deep
    (pair,((_ : a),(_ : b)),xs) => Deep (pair,(a,b),xs)
    row :: @(x,x) => Finish row
    _ => 70
Finish (_,(_ , (_ : ~)),xs) => Build (xs,66)`)]
]
export {cases,spec,leaves}

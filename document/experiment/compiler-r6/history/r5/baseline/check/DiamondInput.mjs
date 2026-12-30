// In each diamond the waiting comparison reaches x through w's head.
// The inner reader reaches that same x through its parent's tail. Two
// comparisons can therefore have many simultaneous divergent edges.
export function program(reverse,match){
    const a='(x : Gate (m,76))',b='(z : Gate (m,82))'
    const pair=reverse?[b,a].join(','):[a,b].join(',')
    return `
Main (m,i : xs) => Build (xs,(66 : 84),(i : 84),~,m)
Build
    (~,x,z,ds,m) => Same ((x,Waiting (ds,Probe (x,z,m))),~,~)
    ((d : xs),x,z,ds,m) => Next (xs,x,z,(x : d),(d : ds),m)
Next (xs,x,z,w,ds,m) => Build (xs,(w : x),(w : z),ds,m)
Waiting
    (~,x) => x
    ((d : ds),x) => ((Waiting (ds,x) : d) : Fault (~,(90)))
Probe (x,z,m) => Echo ((${pair}),~,~)
Gate
    (1,n) => Fault (~,(n))
    _ => 88
Echo
    @(x,x) => 69
    _ => ${match?'(66 : 84)':'70'}
Fault (0,_) => 90
Same
    @(x,x) => (89)
    _ => (78)
`
}


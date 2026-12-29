// The two readers are the two operands of a single comparison.
// One path revisits an ancestor from the opposite path at distance k.
const head=(p,k)=>k?'('+head(p,k-1)+' : Fault (~,(82)))':p
const tail=(p,k)=>k?'(Hold 65 : '+tail(p,k-1)+')':p
function program(k) {
    return `
Main
    (0 : xs) => H Head (xs,Grow (xs,65))
    (1 : xs) => R Head (xs,Grow (xs,65))
    (2 : xs) => T Tail (xs,65)
    (3 : xs) => V Tail (xs,65)
    (4 : xs) => H Head (xs,Fault (~,(76)))
    (5 : xs) => R Head (xs,Fault (~,(76)))
    (6 : xs) => T Tail (xs,Fault (~,(76)))
    (7 : xs) => V Tail (xs,Fault (~,(76)))
H p => Same ((p,${head('p',k)}),~,~)
R p => Same ((${head('p',k)},p),~,~)
T p => Same ((p,${tail('p',k)}),~,~)
V p => Same ((${tail('p',k)},p),~,~)
Same
    @(x, x) => (89)
    _ => (78)
Head
    (~,p) => p
    ((_ : xs),p) => Head (xs,(p : Fault (~,(82))))
Tail
    (~,p) => p
    ((_ : xs),p) => Tail (xs,(Hold 65 : p))
Grow
    (~,p) => p
    ((_ : xs),p) => Grow (xs,(65 : p))
Hold x => (x,x)
Fault (0,_) => 90
`
}
export {program}

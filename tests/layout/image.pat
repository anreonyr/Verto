# Replace only the final Image consumer. Serialize the complete tree,
# excluding allocator offsets. Each node begins with kind and length/value.
build = Image(rows) => sub(trace(Visit(Image(rows),out(Base()))),out(Base())) .
trace = Visit(x,p) => trace(Kind(x,p,typeOf(x))) .
trace = Kind(x,p,k) => seq(byte(p,k),trace(pick(k,Sequence(x,add(p,n1()),k),ScalarValue(x,add(p,n1()))))) .
trace = ScalarValue(x,p) => traceWord(Pair(x,p)) .
trace = Sequence(x,p,k) => trace(Body(x,traceWord(Pair(size(x),p)),k)) .
trace = Body(x,p,k) => trace(pick(size(x),Element(x,p,k),AtEnd(p))) .
trace = AtEnd(p) => p .
trace = Element(x,p,k) => trace(pick(eq(k,n1()),Character(x,p),Child(x,p,k))) .
trace = Character(x,p) => seq(byte(p,octet(x,n0())),trace(Body(rest(x),add(p,n1()),n1()))) .
trace = Child(x,p,k) => trace(Body(rest(x),trace(Visit(head(x),p)),k)) .
traceWord = Pair(v,p) => seq(byte(p,v),seq(byte(add(p,n1()),shr(v,n8())),
    seq(byte(add(p,n2()),shr(v,n16())),seq(byte(add(p,n3()),shr(v,n24())),add(p,n4()))))) .

# Check both shape and field order, then report the raw locations of three Cells.
build = Image(rows) => checkShape(Inputs(Pair(n17(),n29()),cons(n3(),cons(n4(),nil())))) .
checkShape = Inputs(t,x) => seq(checkOne(attach(With(t,n7()))),
    seq(checkTwo(attach(With(t,n5(),n6()))),seq(checkAppend(Sequences(x,cons(n9(),nil()))),
    reportSites(TermAt(t,out(Base())))))) .
checkOne = Pair(c,x,y) => ensure(eq(c,n7()),ensure(eq(x,n17()),ensure(eq(y,n29()),n0()))) .
checkTwo = Pair(a,b,x,y) => ensure(eq(a,n5()),ensure(eq(b,n6()),checkOne(Pair(n7(),x,y)))) .
checkAppend = Sequences(x,y) => seq(checkValues(Values(append(Onto(x,y)))),
    seq(ensure(eq(size(append(Onto(nil(),nil()))),n0()),n0()),
    seq(ensure(eq(head(append(Onto(nil(),y))),n9()),n0()),
    seq(ensure(eq(size(append(Onto(x,nil()))),n2()),n0()),
    seq(ensure(eq(nth(x,n1()),n4()),n0()),ensure(eq(head(y),n9()),n0())))))) .
checkValues = Values(z) => ensure(eq(size(z),n3()),ensure(eq(head(z),n3()),
    ensure(eq(nth(z,n1()),n4()),ensure(eq(head(rest(rest(z))),n9()),n0())))) .
reportSites = TermAt(t,p) => reportSites(Probe(add(shl(n1(),n26()),shl(band(t,sub(shl(n1(),n32()),n1())),n3())),t,p)) .
reportSites = Probe(q,t,p) => seq(put(p,q),seq(put(add(p,n8()),head(t)),
    seq(probeField(Field(q,add(p,n16()))),seq(probeField(Field(add(q,n8()),add(p,n32()))),
    seq(probeField(Field(add(q,n16()),add(p,n48()))),n64()))))) .
probeField = Field(q,p) => seq(put(p,load(q)),put(add(p,n8()),load(add(q,shl(n1(),n25()))))) .

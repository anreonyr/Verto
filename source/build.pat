# The parser and input compiler hand us a Program. Lower the result expressions here.
build = Program(rows) => build(Image(outputs(split(rows)))) .
build = Image(rows) => seq(set(Slot(n6(),rows)),seq(catalog(Catalog(ensure(lt(size(rows),n1024()),size(rows)))),
    startBuild(Mode(load(slot(Key(n1(),rest(head(Xbuild()))))),load(slot(Key(n1(),rest(head(Xgen()))))))))) .
startBuild = Mode(backend,boundary) => seq(set(Slot(n3(),backend)),
    seq(put(pool(Base()),shl(n2(),n62())),seq(put(add(pool(Base()),n8()),shl(n1(),n62())),
    seq(startup(pick(backend,Linux(),Bare())),seq(generate(Fact(Boot(entry(Name(head(File()))),entry(Name(rest(head(Xcompile()))))))),
    seq(clausesAt(Clauses(n1(),get(Slot(n6())),boundary)),finishBuild(End(backend)))))))) .
clausesAt = Clauses(i,xs,b) => clausesAt(pick(size(xs),ClauseAt(i,xs,b),Done())) .
clausesAt = Done() => n0() .
clausesAt = ClauseAt(i,xs,b) => seq(dispatchClause(Clause(i,b,head(xs))),clausesAt(Clauses(add(i,n1()),rest(xs),b))) .
dispatchClause = Clause(i,b,r) => dispatchClause(Kind(i,b,r,category(Class(nth(r,n1()))))) .
dispatchClause = Kind(i,b,r,k) => dispatchClause(pick(isTag(Is(k,Executable())),Execute(i,b,r),Skip())) .
dispatchClause = Skip() => n0() .
dispatchClause = Execute(i,b,r) => dispatchClause(pick(band(lt(n0(),b),lt(sub(b,n1()),i)),BackendClause(i,r),FrontendClause(i,r))) .
dispatchClause = FrontendClause(i,r) => front(Clause(i,nth(r,n2()),nth(r,n3()))) .
dispatchClause = BackendClause(i,r) => native(Clause(i,r)) .
finishBuild = End(backend) => seq(generate(Fact(Deliver())),seq(generate(Fact(Values())),seq(generate(Fact(Scanners())),
    seq(support(pick(backend,Runtime(backend),None())),seq(encode(Span(pick(backend,shl(n1(),n12()),n0()),get(Slot(n0())))),
    finishFile(Result(backend,get(Slot(n0())),add(directory(Base()),get(Slot(n2())))))))))) .
finishFile = Result(backend,end,length) => seq(header(pick(backend,Elf(end,length),Bare())),
    bor(shl(end,n32()),add(shl(n1(),n19()),length))) .
support = None() => n0() .

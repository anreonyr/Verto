# The scanner manifest is data, indexed by the exact Scan text.
scanner = /[A-Za-z_][A-Za-z_0-9]*/ => Identifier() .
scanner = /[01]+/ => BitsRun() .
scanner = /[0-9]+/ => DecimalRun() .
scanner = /"/ => Quote() .
scanner = /[^"\r\n]*/ => LiteralBody() .
scanner = /[^\x2f\r\n]+/ => RegexBody() .
scanner = /(?:[ \t\r\n]|#[^\n]*)*/ => Gap() .
scanner = /fn$/ => FnEnd() .

# Index Image in reverse so each name points to its first clause.
# Keep a separate successor for each clause. Numbers start at one.
row = Row(i) => nth(get(Slot(n6())),sub(i,n1())) .
chain = LinkAt(i) => add(shl(n17(),n20()),shl(i,n3())) .
successor = NextAt(i) => nextCase(NextValue(load(chain(LinkAt(i))))) .
nextCase = NextValue(k) => pick(k,k,NoChoice()) .
category = Class(s) => pick(same(s,rest(head(Xword()))),Format(),
    pick(same(s,rest(head(Xreg()))),RegisterData(),
    pick(same(s,rest(head(Xeffect()))),Ignore(),
    pick(same(s,rest(head(Xscanner()))),Scanner(),Executable())))) .
catalog = Catalog(i) => catalog(pick(i,OneRow(i),Done())) .
catalog = Done() => n0() .
catalog = OneRow(i) => seq(set(Slot(n7(),i)),seq(install(row(Row(i))),catalog(Catalog(sub(i,n1()))))) .
install = Code(name,p,c) => installKind(cat(category(Class(name)),cons(name,cons(p,cons(c,nil()))))) .
installKind = Executable(name,p,c) => linkClause(Chain(slot(Key(n1(),name)),get(Slot(n7())))) .
linkClause = Chain(a,i) => seq(put(chain(LinkAt(i)),load(a)),put(a,i)) .
installKind = Ignore(name,p,c) => n0() .
installKind = Format(name,p,c) => form(Form(nth(p,n1()),nth(p,n2()),c)) .
installKind = RegisterData(name,p,c) => define(Def(slot(Key(n5(),nth(p,n1()))),
    add(n1(),ensure(eq(size(nth(head(c),n1())),n5()),binary(Bits(nth(head(c),n1()))))))) .
installKind = Scanner(name,p,c) => define(Def(slot(Key(n6(),nth(head(nth(p,n1())),n1()))),cons(nth(head(c),n1()),nil()))) .

# Locate slots and infer backwards state at each operation.
isTag = Is(x,t) => same(head(x),head(t)) .
fields = Pattern(p) => nth(p,sub(size(p),n1())) .
names = Names(xs) => names(pick(size(xs),CheckSave(xs),Done())) .
names = Done() => nil() .
names = CheckSave(xs) => names(pick(isTag(Is(head(xs),Save())),Keep(xs),Names(rest(xs)))) .
names = Keep(xs) => cons(head(xs),names(Names(rest(xs)))) .
useSlot = Use(i) => pick(i,pick(eq(i,n1()),Use1(),Use2()),Use0()) .
saveSlot = Save(i) => pick(i,pick(eq(i,n1()),Save1(),Save2()),Save0()) .
bindReg = Slot(i) => pick(i,pick(eq(i,n1()),B1(),B2()),B0()) .
valueReg = Slot(i) => pick(i,pick(eq(i,n1()),V1(),V2()),V0()) .
arity = Count(n) => pick(n,pick(eq(n,n1()),Arity1(),pick(eq(n,n2()),Arity2(),Arity3())),Arity0()) .
liveSite = Op(p) => add(shl(n19(),n20()),shl(p,n4())) .
back = Walk(xs,p,keys) => back(pick(size(xs),Previous(xs,p,keys),End())) .
back = End() => analyze(End()) .
back = Previous(xs,p,keys) => before(BeforeOp(head(xs),p,keys,back(Walk(rest(xs),add(p,n1()),keys)))) .
before = BeforeOp(x,p,k,s) => seq(put(add(liveSite(Op(p)),n8()),sub(size(nth(s,n4())),n1())),
    saveLive(Snapshot(p,transfer(cat(x,cons(k,cons(s,nil()))))))) .
saveLive = Snapshot(p,s) => seq(put(liveSite(Op(p)),snapshot(s)),s) .
transfer = Save(key,item,k,s) => analyze(Before(saveSlot(Save(index(Find(k,key)))),s)) .
transfer = Load(key,k,s) => analyze(Before(useSlot(Use(index(Find(k,key)))),s)) .
transfer = Invoke(name,n,k,s) => analyze(Before(arity(Count(n)),s)) .
transfer = Read(name,k,s) => s .
transfer = Scan(text,k,s) => s .
transfer = Match(text,k,s) => s .
checked = State(a,b,c,stack) => ensure(eq(size(cat(a,cat(b,cat(c,stack)))),n0()),n1()) .

# Lexical inlining, pass-through and calls with resumptions.
rx = Regex(s) => need(Ref(slot(Key(n6(),s)))) .
lexical = Lexical(i) => lexical(Inspect(row(Row(i)),load(chain(LinkAt(i))))) .
lexical = Inspect(r,more) => lexical(pick(more,No(),Look(nth(r,n2()),nth(r,n3())))) .
lexical = No() => n0() .
lexical = Look(p,c) => lexical(pick(band(isTag(Is(p,Text())),eq(size(c),n1())),PatternTest(nth(p,n1()),head(c)),No())) .
lexical = PatternTest(xs,y) => lexical(pick(band(isTag(Is(y,Load())),isTag(Is(head(xs),Save()))),First(xs,y),No())) .
lexical = First(xs,y) => lexical(pick(band(isTag(Is(nth(head(xs),n2()),Scan())),same(nth(y,n1()),nth(head(xs),n1()))),Suffix(xs),No())) .
lexical = Suffix(xs) => lexical(pick(eq(size(xs),n1()),Simple(xs),WithGap(xs))) .
lexical = Simple(xs) => ScanToken(rx(Regex(nth(nth(head(xs),n2()),n1())))) .
lexical = WithGap(xs) => lexical(pick(band(eq(size(xs),n2()),isTag(Is(nth(xs,n1()),Read()))),CheckGap(xs),No())) .
lexical = CheckGap(xs) => lexical(pick(same(nth(nth(xs,n1()),n1()),head(Gap())),Token(xs),No())) .
lexical = Token(xs) => LexToken(rx(Regex(nth(nth(head(xs),n2()),n1())))) .

front = Clause(i,p,c) => front(Prepare(i,p,c,fields(Pattern(p)),get(Slot(n4())))) .
front = Prepare(i,p,c,xs,b) => front(Begin(i,p,c,xs,b,names(Names(xs)),add(n1024(),i),successor(NextAt(i)))) .
front = Begin(i,p,c,xs,b,k,fail,next) =>
    seq(ensure(lt(size(k),n4()),checked(back(Walk(cat(xs,c),b,k)))),
    seq(generate(Fact(Enter(i))),
    seq(generate(Fact(pick(isTag(Is(p,Term())),ChooseTerm(nth(p,n1()),add(size(xs),n1()),next),ChooseText()))),
    seq(matchSteps(Steps(xs,b,k,fail,n1(),n1(),c,eq(load(chain(LinkAt(i))),n0()))),
    seq(results(Output(c,add(b,size(xs)),k)),
    seq(miss(pick(isTag(Is(p,Text())),Miss(fail,next),Skip())),
    set(Slot(n4(),add(b,add(size(xs),size(c))))))))))) .
miss = Miss(f,n) => generate(Fact(Miss(f,n))) .
miss = Skip() => n0() .
matchSteps = Steps(xs,p,k,f,j,pure,c,last) => matchSteps(pick(size(xs),Step(xs,p,k,f,j,pure,c,last),Done())) .
matchSteps = Done() => n0() .
matchSteps = Step(xs,p,k,f,j,pure,c,last) => matchSteps(Continue(xs,p,k,f,j,c,last,
    matching(cat(head(xs),cons(Ctx(p,k,f,j,band(band(pure,last),eq(size(xs),n1())),c),nil()))))) .
matchSteps = Continue(xs,p,k,f,j,c,last,clean) => matchSteps(Steps(rest(xs),add(p,n1()),k,f,add(j,n1()),clean,c,last)) .
matching = Save(key,op,ctx) => afterSave(Saved(key,nth(ctx,n2()),matching(cat(op,cons(ctx,cons(key,nil())))))) .
afterSave = Saved(key,k,clean) => seq(generate(Fact(Bind(bindReg(Slot(index(Find(k,key))))))),clean) .
matching = Item(ctx,key) => seq(generate(Fact(Item(shl(nth(ctx,n4()),n3())))),n1()) .
matching = Match(s,ctx) => seq(generate(Fact(Literal(s,nth(ctx,n3())))),n1()) .
matching = Scan(s,ctx) => seq(generate(Fact(Scan(rx(Regex(s)),nth(ctx,n3())))),n1()) .
matching = Scan(s,ctx,key) => matching(Scan(s,ctx)) .
matching = Read(s,ctx) => readStep(CallStep(entry(Name(s)),ctx,n0())) .
matching = Read(s,ctx,key) => readStep(CallStep(entry(Name(s)),ctx,identityResult(Identity(key,nth(ctx,n6()))))) .
identityResult = Identity(key,c) => identityResult(pick(band(eq(size(c),n1()),isTag(Is(head(c),Load()))),Test(key,c),No())) .
identityResult = Test(key,c) => same(key,nth(head(c),n1())) .
identityResult = No() => n0() .
readStep = CallStep(t,ctx,id) => readStep(Choice(t,nth(ctx,n1()),nth(ctx,n3()),band(id,nth(ctx,n5())),lexical(Lexical(t)))) .
readStep = Choice(t,p,f,pass,lex) => readStep(pick(lex,Inline(lex,f),Regular(t,p,f,pass))) .
readStep = Inline(lex,f) => seq(generate(Fact(token(cat(lex,cons(f,nil()))))),n1()) .
token = ScanToken(proc,f) => Scan(proc,f) .
token = LexToken(proc,f) => Lex(proc,f) .
readStep = Regular(t,p,f,pass) => seq(generate(Fact(pick(pass,Forward(t),Read(t,add(n2048(),p),load(liveSite(Op(p))),f)))),n0()) .
matching = Plus(op,ctx,key) => repeatStep(Loop(op,nth(ctx,n1()),Plus(nth(ctx,n3())))) .
matching = Star(op,ctx,key) => repeatStep(Loop(op,nth(ctx,n1()),Star())) .
repeatStep = Loop(op,p,min) => seq(generate(Fact(Repeat(entry(Name(nth(op,n1()))),add(shl(n1(),n13()),p),
    add(n2048(),p),add(shl(n1(),n14()),p),load(liveSite(Op(p))),min))),n0()) .

results = Output(xs,p,k) => results(pick(size(xs),Emit(xs,p,k),Return())) .
results = Return() => generate(Fact(Return())) .
results = Emit(xs,p,k) => results(WithSlot(xs,p,k,load(add(liveSite(Op(p)),n8())))) .
results = WithSlot(xs,p,k,h) => results(Advance(xs,p,k,evalOp(cat(head(xs),cons(Eval(p,k,h,valueReg(Slot(ensure(lt(h,n3()),h))),eq(size(xs),n1())),nil()))))) .
results = Advance(xs,p,k,tail) => results(pick(tail,Done(),Output(rest(xs),add(p,n1()),k))) .
results = Done() => n0() .
evalOp = Load(name,e) => seq(generate(Fact(Load(nth(e,n4()),bindReg(Slot(index(Find(nth(e,n2()),name))))))),n0()) .
evalOp = Invoke(name,n,e) => evalOp(pick(upper(Name(name)),ConstructValue(name,n,e),Dispatch(name,e,load(slot(Key(n1(),name)))))) .
upper = Name(s) => band(lt(n64(),octet(s,n0())),lt(octet(s,n0()),n91())) .
evalOp = ConstructValue(name,n,e) => seq(generate(Fact(Construct(nth(e,n4()),name,
    spread(SpreadAt(n,nth(e,n3())))))),n0()) .
spread = SpreadAt(n,h) => pick(n,pick(eq(n,n1()),Spread(valueReg(Slot(h))),
    pick(eq(n,n2()),Spread(valueReg(Slot(h)),valueReg(Slot(add(h,n1())))),Spread(V0(),V1(),V2()))),Spread()) .
evalOp = Dispatch(s,e,t) => evalOp(pick(t,CallRule(t,e),Builtin(s,nth(e,n4()),valueReg(Slot(add(nth(e,n3()),n1())))))) .
evalOp = Builtin(s,a,b) => seq(ensure(known(Primitive(s)),n1()),seq(generate(Fact(builtin(Primitive(s,a,b)))),n0())) .
builtin = Primitive(s,a,b) => pick(same(s,rest(head(Xnil()))),Nil(a),
    pick(same(s,rest(head(Xcons()))),Cons(a,b),pick(same(s,rest(head(Xcat()))),Cat(a,b),
    pick(same(s,rest(head(Xsize()))),Size(a),pick(same(s,rest(head(Xsplit()))),Split(a),
    Number(a)))))) .
evalOp = CallRule(t,e) => seq(generate(Fact(pick(nth(e,n5()),Tail(t,nth(e,n4())),
    Invoke(t,add(n2048(),nth(e,n1())),load(liveSite(Op(nth(e,n1())))),nth(e,n4()),
    pick(isTag(Is(nth(row(Row(t)),n2()),Term())),Matched(),Whole()))))),nth(e,n5())) .
known = Primitive(s) => bor(bor(same(s,rest(head(Xnil()))),same(s,rest(head(Xcons())))),
    bor(bor(same(s,rest(head(Xcat()))),same(s,rest(head(Xsize())))),
    bor(same(s,rest(head(Xsplit()))),same(s,rest(head(Xnumber())))))) .

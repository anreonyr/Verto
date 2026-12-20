# The old boot and selectors are shared. In self-host mode Finished feeds
# the actual Image to the backend. The old mode still stops at the Image.
exitMode = Mode(active) => pick(active,Jump(BackendEntry()),Block(Move(Status(),Zero()),Stop())) .
accessLiteral = Mode(active,d,tag) => pick(active,Block(Li(d,Right(PoolOffset(tag),N11())),Slli(d,d,N11()),Add(d,d,Pool()),
    Ld(d,d,Mask(PoolOffset(tag),N11()))),Ld(d,Pool(),PoolOffset(tag))) .

# General Term clauses have a larger expression stack than the frontend.
# B1 is the frame base. 0 = link, 8 = input, 16+8*h = value h.
native = Clause(i,r) => native(Decode(i,nth(r,n1()),nth(r,n2()),nth(r,n3()))) .
native = Decode(i,name,p,c) => native(Begin(i,name,nth(p,n1()),nth(p,n2()),c,
    pick(load(chain(LinkAt(i))),load(chain(LinkAt(i))),Invalid()))) .
native = Begin(i,name,tag,args,c,next) => seq(lower(Lower(Block(Label(i),
    Length(A(),Input()),Li(B(),add(size(args),n1())),Ne(A(),B(),next),
    Address(A(),Input()),Ld(V0(),A(),N0()),Literal(V1(),tag),
    compareTag(Compare(same(name,rest(head(Xintrinsic()))),next)),
    Srli(A(),B1(),N24()),Ne(A(),Zero(),Exhausted()),
    Sd(Link(),B1(),N0()),Sd(Input(),B1(),N8())))),
    expression(Work(c,args,n0()))) .
# Intrinsic names come from source text. Constructor tags in all other
# matches come from a single interned literal pool.
compareTag = Compare(dynamic,next) => pick(dynamic,
    Block(Move(B2(),Link()),Call(SameText()),Move(Link(),B2()),Eq(Value(),Zero(),next)),
    Ne(V0(),V1(),next)) .
offset = Stack(h) => add(n16(),shl(ensure(lt(h,n245()),h),n3())) .
expression = Work(xs,k,h) => expression(pick(size(xs),Step(xs,k,h),ReturnValue(h))) .
expression = ReturnValue(h) => seq(ensure(eq(h,n1()),h),lower(Lower(Block(
    Ld(Value(),B1(),N16()),Ld(Link(),B1(),N0()),Ret())))) .
expression = Step(xs,k,h) => operation(cat(head(xs),cons(Work(rest(xs),k,h),nil()))) .
operation = Load(key,w) => operation(LoadSlot(index(Find(nth(w,n2()),key)),w)) .
operation = LoadSlot(i,w) => seq(lower(Lower(Block(Ld(A(),B1(),N8()),Address(A(),A()),
    Ld(Value(),A(),shl(add(i,n1()),n3()))))),storeValue(w)) .
operation = Invoke(name,n,w) => invokeAt(cat(w,cons(name,cons(n,nil())))) .
invokeAt = Work(xs,k,h,name,n) => invokeAt(Apply(name,n,Work(xs,k,sub(ensure(lt(n,add(h,n1())),h),n)))) .
invokeAt = Apply(name,n,w) => invokeAt(pick(upper(Name(name)),MakeTerm(name,n,w),Dispatch(name,n,w,load(slot(Key(n1(),name)))))) .
invokeAt = MakeTerm(name,n,w) => seq(lower(Lower(Block(Literal(V0(),name),Li(V1(),n),
    Addi(V2(),B1(),offset(Stack(nth(w,n3())))),Call(MakeNode())))),storeValue(w)) .
invokeAt = Dispatch(name,n,w,dest) => invokeAt(pick(dest,RuleCall(dest,n,w),Local(name,n,w))) .
invokeAt = RuleCall(d,n,w) => seq(ensure(eq(n,n1()),n),invokeAt(pick(size(nth(w,n1())),
    Suspend(d,w,offset(Stack(nth(w,n3())))),Tail(d,nth(w,n3()))))) .
invokeAt = Tail(d,h) => seq(ensure(eq(h,n0()),h),lower(Lower(Block(
    Ld(Input(),B1(),N16()),Ld(Link(),B1(),N0()),Jump(d))))) .
invokeAt = Suspend(d,w,delta) => seq(lower(Lower(Block(Ld(Input(),B1(),delta),
    Addi(B1(),B1(),delta),Call(d),Addi(B1(),B1(),Minus(N0(),delta))))),storeValue(w)) .
storeValue = Work(xs,k,h) => seq(lower(Lower(Sd(Value(),B1(),offset(Stack(h))))),
    expression(Work(xs,k,add(h,n1())))) .
invokeAt = Local(name,n,w) => invokeAt(pick(eq(n,n0()),Nullary(name,w),Primitive(name,n,w))) .
invokeAt = Nullary(name,w) => invokeAt(pick(same(name,rest(head(Xnil()))),Primitive(name,n0(),w),SmallNumber(name,w))) .
invokeAt = SmallNumber(name,w) => seq(ensure(eq(octet(name,n0()),n110()),n1()),
    seq(lower(Lower(constant(ValueOf(number(rest(name)))))),storeValue(w))) .
constant = ValueOf(v) => pick(lt(v,n2048()),Li(Value(),v),
    Block(Li(Value(),shr(v,n11())),Slli(Value(),Value(),N11()),Addi(Value(),Value(),band(v,n2047())))) .
invokeAt = Primitive(name,n,w) => seq(lower(Lower(Block(
    loadArgs(Args(n,offset(Stack(nth(w,n3()))))),intrinsic(cons(name,nil()))))),storeValue(w)) .
loadArgs = Args(n,p) => Block(pick(n,Ld(V0(),B1(),p),Block()),
    pick(lt(n1(),n),Ld(V1(),B1(),add(p,n8())),Block()),
    pick(lt(n2(),n),Ld(V2(),B1(),add(p,n16())),Block())) .

# Allocate once and copy a contiguous argument range into the new vector.
support = Runtime(build) => lower(Lower(Block(
    Label(BackendEntry()),Move(Input(),Value()),Li(B1(),N1()),Slli(B1(),B1(),N23()),
    Call(build),Jump(WriteResult()),
    Label(MakeNode()),Addi(D(),V1(),N1()),Add(E(),Free(),D()),Lt(Top(),E(),Exhausted()),
    Vector(Value(),Free(),D()),Index(A(),Free()),Move(Free(),E()),Sd(V0(),A(),N0()),
    Label(NodeNext()),Eq(V1(),Zero(),NodeEnd()),Ld(B(),V2(),N0()),Sd(B(),A(),N8()),
    Addi(V2(),V2(),N8()),Addi(A(),A(),N8()),Addi(V1(),V1(),M1()),Jump(NodeNext()),
    Label(NodeEnd()),Ret(),
    Label(SameText()),Li(Value(),N1()),Eq(V0(),V1(),TextDone()),Li(Value(),N0()),
    Length(C(),V0()),Length(D(),V1()),Ne(C(),D(),TextDone()),
    ByteAddress(A(),V0()),ByteAddress(B(),V1()),Label(TextNext()),Eq(C(),Zero(),TextYes()),
    Lbu(D(),A(),N0()),Lbu(E(),B(),N0()),Ne(D(),E(),TextDone()),
    Addi(A(),A(),N1()),Addi(B(),B(),N1()),Addi(C(),C(),M1()),Jump(TextNext()),
    Label(TextYes()),Li(Value(),N1()),Label(TextDone()),Ret()))) .

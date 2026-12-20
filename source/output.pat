# Dynamic dispatch with one or two additional fields, always after the tag.
# The original fields keep their order. Only ordinary sequence access is used.
attach = With(t,a) => cons(head(t),cons(a,rest(t))) .
attach = With(t,a,b) => cons(head(t),cons(a,cons(b,rest(t)))) .

# split chooses the clause. Both clauses receive the unchanged right suffix.
append = Onto(xs,ys) => append(attach(With(split(xs),ys))) .
append = Nil(ys) => ys .
append = Cons(ys,x,xs) => cons(x,append(Onto(xs,ys))) .

# Build the postorder instruction stream directly onto its continuation.
outputs = Nil() => nil() .
outputs = Cons(r,tail) => cons(output(r),outputs(split(tail))) .
output = Clause(name,p,e) => Code(name,p,emit(attach(With(e,nil())))) .
emit = Var(out,name) => cons(Load(name),out) .
emit = Bits(out,text) => cons(Const(text),out) .
emit = Slice(out,name,hi,lo) => cons(Load(name),cons(Cut(number(hi),number(lo)),out)) .
emit = Pack(out,items) => expressions(Into(items,cons(Join(size(items)),out))) .
emit = Call(out,name,args) => application(pick(same(name,rest(head(Xfn()))),
    Lambda(args,out),Named(name,args,out))) .
application = Named(name,args,out) => expressions(Into(args,cons(Invoke(name,size(args)),out))) .
application = Lambda(args,out) => function(pick(eq(size(args),n2()),Parameters(args,out),Invalid())) .
function = Parameters(args,out) => cons(Close(parameter(head(args)),emit(attach(With(nth(args,n1()),nil())))),out) .
parameter = Var(name) => name .
expressions = Into(xs,out) => expressions(pick(size(xs),NextExpr(xs,out),Suffix(out))) .
expressions = Suffix(out) => out .
expressions = NextExpr(xs,out) => emit(attach(With(head(xs),expressions(Into(rest(xs),out))))) .

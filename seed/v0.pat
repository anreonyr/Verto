# The parser for this file. Gap is explicit and belongs to this grammar.
File = Gap rules:Rule+ => Module(rules) .
Rule = name:Name "=" Gap left:Pattern "=>" Gap right:Expr "." Gap
    => Rule(name, left, right) .

# Source patterns lower to the same sequence of matching operations.
Pattern = "[" Gap fields:Field+ "]" Gap => Layout(fields) .
Field = name:Name ":" Gap width:Index => Width(name, width) .
Field = bits:/[01]+/ Gap => Fixed(bits) .
Pattern = name:Name "(" Gap args:Args ")" Gap => Shape(name, args) .
Pattern = parts:Part+ => Seq(parts) .
Part = key:Name ":" Gap item:Repeat => Bind(key, item) .
Part = item:Repeat => item .
Repeat = atom:Atom "*" Gap => Many(atom) .
Repeat = atom:Atom "+" Gap => Some(atom) .
Repeat = atom:Atom => atom .

Atom = /"/ text:/[^"\r\n]*/ /"/ Gap => Lit(text) .
Atom = "/" body:/[^\x2f\r\n]+/ "/" Gap => Regex(body) .
Atom = name:Name => Use(name) .

# Result expressions. Bit literals retain their leading zeroes.
Expr = "[" Gap fields:Expr+ "]" Gap => Pack(fields) .
Expr = name:Name "(" Gap args:Args ")" Gap => Call(name, args) .
Expr = name:Name "[" Gap hi:Index ":" Gap lo:Index "]" Gap => Slice(name, hi, lo) .
Expr = name:Name "[" Gap bit:Index "]" Gap => Slice(name, bit, bit) .
Expr = name:Name => Var(name) .
Expr = bits:/[01]+/ Gap => Bits(bits) .
Args = first:Expr rest:Next* => cons(first, rest) .
Args = "" => nil() .
Next = "," Gap value:Expr => value .
Index = n:/[0-9]+/ Gap => n .
Name = text:/[A-Za-z_][A-Za-z_0-9]*/ Gap => text .
Gap = text:/(?:[ \t\r\n]|#[^\n]*)*/ => text .
# A compiler for the Pattern VM. The parser supplies Module, Rule and Expr terms.
compile = Module(rules) => Image(clauses(split(rules))) .
clauses = Nil() => nil() .
clauses = Cons(r, tail) => cons(clause(r), clauses(split(tail))) .
clause = Rule(name, left, right) => Code(name, pattern(left), emit(right)) .

# Input programs. Each instruction advances the cursor and returns a value.
pattern = Seq(parts) => Text(steps(split(parts))) .
pattern = Shape(tag, fields) => Term(tag, members(split(fields))) .
pattern = Layout(fields) => Word(layout(split(fields))) .
steps = Nil() => nil() .
steps = Cons(p, tail) => cons(step(p), steps(split(tail))) .
step = Bind(name, atom) => Save(name, step(atom)) .
step = Use(name) => Read(name) .
step = Lit(text) => Match(text) .
step = Regex(text) => Scan(text) .
step = Many(atom) => Star(step(atom)) .
step = Some(atom) => Plus(step(atom)) .
members = Nil() => nil() .
members = Cons(v, tail) => cons(Save(identifier(v), Item()), members(split(tail))) .
identifier = Var(name) => name .
layout = Nil() => nil() .
layout = Cons(f, tail) => cons(field(f), layout(split(tail))) .
field = Width(name, width) => Save(name, Take(number(width))) .
field = Fixed(bits) => Match(bits) .

# Output programs. Postorder traversal makes the value stack explicit.
emit = Var(name) => cons(Load(name), nil()) .
emit = Bits(text) => cons(Const(text), nil()) .
emit = Slice(name, hi, lo) => cons(Load(name), cons(Cut(number(hi), number(lo)), nil())) .
emit = Pack(items) => cat(expressions(split(items)), cons(Join(size(items)), nil())) .
emit = Call(name, args) => application(cat(kind(name), cons(args, nil()))) .
kind = /fn$/ => Lambda() .
kind = name:/[A-Za-z_][A-Za-z_0-9]*/ => Named(name) .
application = Named(name, args) => cat(expressions(split(args)), cons(Invoke(name, size(args)), nil())) .
application = Lambda(args) => function(cat(Parameters(), args)) .
function = Parameters(param, body) => cons(Close(identifier(param), emit(body)), nil()) .
expressions = Nil() => nil() .
expressions = Cons(e, tail) => cat(emit(e), expressions(split(tail))) .
# Specialization. Each input term is a static fact about the loaded Image.
# Block concatenates emitted instruction terms. Entry labels are code Sites.
gen = Boot(file, compile) => Block(
    Label(Origin()), Pack(Down(), K(), Parsed()), Move(Pos(), Zero()), Jump(file),
    Label(Parsed()), CheckEnd(), Move(Input(), Value()),
    Pack(Down(), K(), Finished()), Move(Pos(), Zero()), Jump(compile),
    Label(Finished()), exitMode(Mode(get(Slot(n3())))),
    Label(Reject()), Li(Status(), N1()), failure(Mode(get(Slot(n3())))),
    Label(Exhausted()), Li(Status(), N2()), failure(Mode(get(Slot(n3())))),
    Label(Invalid()), Li(Status(), N3()), failure(Mode(get(Slot(n3())))),
    Label(NoChoice()), Move(Ok(), Zero()), Jump(Deliver())) .

gen = Enter(where) => Block(Label(where), Move(Start(), Pos())) .
gen = ChooseText() => Block(Move(Mark(), Free()), Move(Base(), Temp())) .
gen = ChooseTerm(tag, count, next) => Block(
    Length(A(), Input()), Li(B(), count), Ne(A(), B(), next),
    Address(A(), Input()), Ld(B(), A(), N0()), Literal(C(), tag), Ne(B(), C(), next),
    Move(Mark(), Free()), Move(Base(), Temp())) .
gen = Miss(here, next) => Block(Label(here), Move(Free(), Mark()), Move(Temp(), Base()),
    Move(Pos(), Start()), Jump(next)) .

# Text matching and static Item offsets. No dynamic rule numbers.
gen = Item(offset) => Block(Address(A(), Input()), Ld(Value(), A(), offset)) .
gen = Literal(text, fail) => Block(Literal(H(), text), Call(Compare()), Eq(Ok(), Zero(), fail)) .
gen = Scan(proc, fail) => Block(Call(proc), Eq(Ok(), Zero(), fail)) .
gen = Lex(proc, fail) => Block(Call(proc), Eq(Ok(), Zero(), fail),
    Move(V0(), Value()), Call(Gap()), Move(Value(), V0())) .
gen = Bind(slot) => Move(slot, Value()) .
gen = Forward(target) => Jump(target) .

# The very same symbolic term serves for construction and field extraction.
gen = Read(target, site, live, fail) => Block(
    relative(At(site)),
    save(AfterRead(Site(), Start(), Mark(), live, K())),
    Jump(target), Label(site),
    restore(AfterRead(Site(), Start(), Mark(), live, K())),
    Move(Base(), Temp()), Eq(Ok(), Zero(), fail)) .
gen = Repeat(target, loop, site, finish, live, minimum) => Block(
    Label(loop), relative(At(site)),
    Sub(Base(), ScratchLimit(), Base()), save(AfterRepeat(Site(), Start(), Mark(), Base(), Pos(), live, K())),
    Jump(target), Label(site), Move(H(), Pos()),
    restore(AfterRepeat(Site(), Start(), Mark(), Base(), Pos(), live, K())),
    Sub(Base(), ScratchLimit(), Base()), Eq(Ok(), Zero(), finish), Ge(Pos(), H(), Invalid()),
    Move(Pos(), H()), Ge(Temp(), ScratchLimit(), Exhausted()),
    Sd(Value(), Temp(), N0()), Addi(Temp(), Temp(), N8()), Jump(loop),
    Label(finish), check(minimum), Call(Collect())) .
check = Plus(fail) => Eq(Temp(), Base(), fail) .
check = Star() => Block() .

# Evaluate. The generator has already computed the stack offsets.
gen = Load(dst, src) => Move(dst, src) .
gen = Construct(dst, tag, fields) => Pack(Up(), dst, Named(tag, fields)) .
gen = Tail(target, arg) => Block(Move(Input(), arg), Move(Pos(), Zero()), Jump(target)) .
gen = Invoke(target, site, live, arg, full) => Block(
    relative(At(site)), save(AfterCall(Site(), live, K())),
    Move(Input(), arg), Move(Pos(), Zero()), Jump(target),
    Label(site), restore(AfterCall(Site(), live, K())),
    Eq(Ok(), Zero(), Invalid()), check(full), Move(arg, Value())) .
check = Whole() => CheckEnd() .
check = Matched() => Block() .
gen = Return() => Block(Move(Value(), V0()), Li(Ok(), N1()), Jump(Deliver())) .

# Only the arena and the term's ordinary fields determine its representation.
save = AfterRead(site, start, mark, live, k) => Pack(Down(), K(), AfterRead(site, start, mark, live, k)) .
save = AfterRepeat(site, start, mark, base, pos, live, k) => Pack(Down(), K(), AfterRepeat(site, start, mark, base, pos, live, k)) .
save = AfterCall(site, live, k) => Pack(Down(), K(), AfterCall(site, live, k)) .
restore = AfterRead(site, start, mark, live, k) => Unpack(K(), AfterRead(site, start, mark, live, k)) .
restore = AfterRepeat(site, start, mark, base, pos, live, k) => Unpack(K(), AfterRepeat(site, start, mark, base, pos, live, k)) .
restore = AfterCall(site, live, k) => Unpack(K(), AfterCall(site, live, k)) .

gen = Deliver() => Block(Label(Deliver()), Address(A(), K()), Ld(B(), A(), N0()),
    Literal(C(), Parsed()), Eq(B(), C(), RootParsed()),
    Literal(C(), Finished()), Eq(B(), C(), RootFinished()),
    Literal(C(), AfterCall()), Eq(B(), C(), Resume()),
    Literal(C(), AfterRead()), Eq(B(), C(), Resume()),
    Literal(C(), AfterRepeat()), Ne(B(), C(), Invalid()),
    Label(Resume()), Ld(Site(), A(), N8()), Adr(B(), Origin()), Add(Site(), Site(), B()), Indirect(Site()),
    Label(RootParsed()), Eq(Ok(), Zero(), Reject()), Addi(Top(), Top(), N1()), Jump(Parsed()),
    Label(RootFinished()), Eq(Ok(), Zero(), Invalid()), Addi(Top(), Top(), N1()), Jump(Finished())) .

# Resume Sites are byte offsets in the code space.
relative = At(site) => Block(Adr(Site(), site), Adr(A(), Origin()), Sub(Site(), Site(), A())) .
# A starts the span, B ends the input, C is the moving cursor.
begin = At(label) => Block(Label(label), ByteAddress(A(), Input()), Length(B(), Input()),
    Add(B(), A(), B()), Add(A(), A(), Pos()), Move(C(), A())) .
gen = Scanners() => Block(
    begin(At(Compare())), ByteAddress(E(), H()), Length(F(), H()), Add(F(), E(), F()),
    Label(CompareNext()), Ge(E(), F(), Accept()), Ge(C(), B(), Fail()),
    Lbu(D(), C(), N0()), Lbu(G(), E(), N0()), Ne(D(), G(), Fail()),
    Addi(E(), E(), N1()), Addi(C(), C(), N1()), Jump(CompareNext()),
    begin(At(Gap())), Label(Space()), Ge(C(), B(), Accept()), Lbu(D(), C(), N0()),
    Is(N35(), Comment()), Is(N32(), White()), Is(N9(), White()), Is(N10(), White()),
    Is(N13(), White()), Jump(Accept()),
    Label(Comment()), Addi(C(), C(), N1()), Ge(C(), B(), Accept()), Lbu(D(), C(), N0()),
    IsNot(N10(), Comment()), Label(White()), Addi(C(), C(), N1()), Jump(Space()),

    begin(At(Identifier())), Ge(C(), B(), Fail()), Lbu(D(), C(), N0()),
    alpha(To(IdentNext())), Jump(Fail()), Label(IdentNext()), Addi(C(), C(), N1()),
    Ge(C(), B(), Accept()), Lbu(D(), C(), N0()), Range(N48(), N57(), IdentNext()),
    alpha(To(IdentNext())), Jump(Accept()),

    digits(Through(BitsRun(), N49(), MoreBits(), BitStep())),
    digits(Through(DecimalRun(), N57(), MoreDigits(), DigitStep())),
    begin(At(Quote())), Ge(C(), B(), Fail()), Lbu(D(), C(), N0()),
    IsNot(N34(), Fail()), Addi(C(), C(), N1()), Jump(Accept()),
    body(Until(LiteralBody(), N34(), LitLoop(), Accept())),
    body(Until(RegexBody(), N47(), RegexLoop(), Nonempty())),

    begin(At(FnEnd())), Sub(D(), B(), C()), Li(E(), N2()), Ne(D(), E(), Fail()),
    Lbu(D(), C(), N0()), IsNot(N102(), Fail()), Lbu(D(), C(), N1()), IsNot(N110(), Fail()),
    Addi(C(), C(), N2()), Jump(Accept()),

    Label(Nonempty()), Eq(A(), C(), Fail()),
    Label(Accept()), Sub(C(), C(), A()), Sub(A(), A(), Bytes()),
    Text(Value(), A(), C()), Add(Pos(), Pos(), C()), Li(Ok(), N1()), Ret(),
    Label(Fail()), Move(Ok(), Zero()), Ret()) .
alpha = To(label) => Block(Is(N95(), label), Range(N65(), N90(), label), Range(N97(), N122(), label)) .
digits = Through(label, high, loop, step) => Block(begin(At(label)), Label(loop),
    Ge(C(), B(), Nonempty()), Lbu(D(), C(), N0()), Range(N48(), high, step),
    Jump(Nonempty()), Label(step), Addi(C(), C(), N1()), Jump(loop)) .
body = Until(label, delimiter, loop, finish) => Block(begin(At(label)), Label(loop),
    Ge(C(), B(), finish), Lbu(D(), C(), N0()), Is(delimiter, finish), Is(N13(), finish),
    Is(N10(), finish), Addi(C(), C(), N1()), Jump(loop)) .
# Vectors use contiguous Cells. No LINK is needed in this target.
gen = Size(x) => Length(x, x) .
gen = Nil(x) => Empty(x) .
gen = Split(x) => Block(Move(D(), x), Call(Split()), Move(x, Value())) .
gen = Number(x) => Block(Move(D(), x), Call(Number()), Move(x, Value())) .
gen = Cat(x, y) => Block(Move(D(), x), Move(E(), y), Call(Cat()), Move(x, Value())) .
gen = Cons(x, y) => Block(Single(D(), x), Move(E(), y), Call(Cat()), Move(x, Value())) .

gen = Values() => Block(
    Label(Split()), Length(E(), D()), Eq(E(), Zero(), SplitEmpty()),
    Address(A(), D()), Ld(F(), A(), N0()), Li(B(), N1()), Slli(B(), B(), N32()),
    Sub(D(), D(), B()), Addi(D(), D(), N1()),
    Pack(Up(), Value(), Cons(F(), D())), Ret(),
    Label(SplitEmpty()), Pack(Up(), Value(), Nil()), Ret(),

    Label(Number()), ByteAddress(E(), D()), Length(F(), D()), Add(F(), E(), F()),
    Move(Value(), Zero()), Label(Decimal()), Ge(E(), F(), DecimalEnd()),
    Lbu(A(), E(), N0()), Addi(A(), A(), M48()), Slli(B(), Value(), N3()),
    Slli(C(), Value(), N1()), Add(Value(), B(), C()), Add(Value(), Value(), A()),
    Srli(B(), Value(), N32()), Ne(B(), Zero(), Invalid()),
    Addi(E(), E(), N1()), Jump(Decimal()), Label(DecimalEnd()), Ret(),

    Label(Cat()), Length(B(), D()), Length(C(), E()), Add(F(), B(), C()),
    Address(D(), D()), Address(E(), E()), Slli(B(), B(), N3()), Slli(C(), C(), N3()),
    Add(B(), D(), B()), Add(C(), E(), C()), Jump(Copy()),
    Label(Collect()), Move(D(), Base()), Move(B(), Temp()), Move(Temp(), Base()),
    Sub(F(), B(), D()), Srli(F(), F(), N3()), Move(E(), Zero()), Move(C(), Zero()),
    Label(Copy()), Vector(Value(), Free(), F()), Index(A(), Free()), Add(Free(), Free(), F()),
    Lt(Top(), Free(), Exhausted()), Label(CopyFirst()), Ge(D(), B(), CopySecond()),
    Ld(G(), D(), N0()), Sd(G(), A(), N0()), Addi(D(), D(), N8()), Addi(A(), A(), N8()), Jump(CopyFirst()),
    Label(CopySecond()), Ge(E(), C(), Copied()), Ld(G(), E(), N0()), Sd(G(), A(), N0()),
    Addi(E(), E(), N8()), Addi(A(), A(), N8()), Jump(CopySecond()), Label(Copied()), Ret()) .
# Traverse each clause backwards. The final expression produces one value.
# A binding is [] or [its register]. The last field is a unary stack height.
analyze = End() => State(nil(), nil(), nil(), cons(Unit(), nil())) .
analyze = Before(change, state) => update(cat(change, state)) .
update = Use0(tag, a, b, c, stack) => State(cons(B0(), nil()), b, c, pop(split(stack))) .
update = Use1(tag, a, b, c, stack) => State(a, cons(B1(), nil()), c, pop(split(stack))) .
update = Use2(tag, a, b, c, stack) => State(a, b, cons(B2(), nil()), pop(split(stack))) .
update = Save0(tag, a, b, c, stack) => State(nil(), b, c, stack) .
update = Save1(tag, a, b, c, stack) => State(a, nil(), c, stack) .
update = Save2(tag, a, b, c, stack) => State(a, b, nil(), stack) .
update = Arity0(tag, a, b, c, stack) => State(a, b, c, pop(split(stack))) .
update = Arity1(tag, a, b, c, stack) => State(a, b, c, stack) .
update = Arity2(tag, a, b, c, stack) => State(a, b, c, cons(Unit(), stack)) .
update = Arity3(tag, a, b, c, stack) => State(a, b, c, cons(Unit(), cons(Unit(), stack))) .
pop = Cons(x, tail) => tail .

# During Read the expression stack is empty. During unary Invoke its last
# item is the argument, so only the values below it survive the call.
snapshot = State(a, b, c, stack) => cat(Fields(), cat(a, cat(b, cat(c, prefix(split(stack)))))) .
prefix = Nil() => nil() .
prefix = Cons(arg, tail) => below(split(tail)) .
below = Nil() => nil() .
below = Cons(x, tail) => cons(V0(), more(split(tail))) .
more = Nil() => nil() .
more = Cons(x, tail) => cons(V1(), nil()) .
# Each rule removes a pseudo operation. Block order is emission order.
select = Jump(where) => Jal(Zero(), Relative(where)) .
select = Call(where) => Jal(Link(), Relative(where)) .
select = Ret() => Jalr(Zero(), Link(), N0()) .
select = Indirect(r) => Jalr(Zero(), r, N0()) .
select = Stop() => Ebreak() .
select = Move(d, a) => Addi(d, a, N0()) .
select = Li(d, n) => Addi(d, Zero(), n) .
select = Literal(d, tag) => accessLiteral(Mode(get(Slot(n3())), d, tag)) .
select = Eq(a, b, target) => Block(Bne(a, b, N8()), Jump(target)) .
select = Ne(a, b, target) => Block(Beq(a, b, N8()), Jump(target)) .
select = Ge(a, b, target) => Block(Bltu(a, b, N8()), Jump(target)) .
select = Lt(a, b, target) => Block(Bgeu(a, b, N8()), Jump(target)) .
select = Adr(d, target) => Block(Auipc(d, High(target)), Addi(d, d, Low(target))) .
select = Address(d, src) => Block(Slli(d, src, N32()), Srli(d, d, N29()), Add(d, Cells(), d)) .
select = Index(d, src) => Address(d, src) .
select = ByteAddress(d, src) => Block(Slli(d, src, N32()), Srli(d, d, N32()), Add(d, d, Bytes())) .
select = Length(d, src) => Block(Slli(d, src, N2()), Srli(d, d, N34())) .
select = Text(d, at, n) => Block(Slli(d, n, N32()), Or(d, d, at), Ld(H(), Pool(), N8()), Or(d, d, H())) .
select = Vector(d, at, n) => Block(Slli(d, n, N32()), Or(d, d, at), Ld(H(), Pool(), N0()), Or(d, d, H())) .
select = Empty(d) => Ld(d, Pool(), N0()) .
select = Single(d, src) => Block(Ge(Free(), Top(), Exhausted()), Index(A(), Free()), Sd(src, A(), N0()),
    VectorAt(d, Free(), N1()), Addi(Free(), Free(), N1())) .
select = Is(n, target) => Block(Li(E(), n), Eq(D(), E(), target)) .
select = IsNot(n, target) => Block(Li(E(), n), Ne(D(), E(), target)) .
select = Range(lo, hi, target) => Block(Addi(E(), D(), Minus(N0(), lo)), Sltiu(E(), E(), Plus(Minus(hi, lo), N1())), Ne(E(), Zero(), target)) .
select = CheckEnd() => Block(Length(A(), Input()), Ne(A(), Pos(), Reject())) .

# A record has a tag and its fields. A nested vector follows its outer record.
select = Pack(area, dst, shape) => place(cat(area, cons(dst, cons(shape, nil())))) .
select = Unpack(src, shape) => Block(Address(A(), src), unpack(shape)) .
place = Up(dst, shape) => construct(cat(shape, cons(dst, nil()))) .
place = Down(dst, shape) => saveRecord(cat(shape, cons(dst, nil()))) .
construct = Named(tag, fields, dst) => ordinary(cat(fields, cons(tag, cons(dst, nil())))) .

ordinary = Spread(tag, dst) => Block(UpStart(tag, N1()), UpEnd(dst, N1())) .
ordinary = Spread(a, tag, dst) => Block(UpStart(tag, N2()), Sd(a, A(), N8()), UpEnd(dst, N2())) .
ordinary = Spread(a, b, tag, dst) => Block(UpStart(tag, N3()), Sd(a, A(), N8()), Sd(b, A(), N16()), UpEnd(dst, N3())) .
ordinary = Spread(a, b, c, tag, dst) => Block(UpStart(tag, N4()), Sd(a, A(), N8()), Sd(b, A(), N16()), Sd(c, A(), N24()), UpEnd(dst, N4())) .

select = UpStart(tag, n) => Block(Addi(B(), Free(), n), Lt(Top(), B(), Exhausted()), Index(A(), Free()), Literal(B(), tag), Sd(B(), A(), N0())) .
select = UpEnd(dst, n) => Block(VectorAt(dst, Free(), n), Addi(Free(), Free(), n)) .
select = VectorAt(dst, at, n) => Block(Empty(dst), Li(C(), n), Slli(C(), C(), N32()), Or(dst, dst, C()), Or(dst, dst, at)) .
select = DownStart(tag, total) => Block(Li(B(), total), Lt(Top(), B(), Exhausted()), Addi(Top(), Top(), Minus(N0(), total)),
    Lt(Top(), Free(), Exhausted()), Index(A(), Top()), Literal(B(), tag), Sd(B(), A(), N0())) .

saveRecord = Parsed(dst) => Block(DownStart(Parsed(), N1()), VectorAt(dst, Top(), N1())) .
saveRecord = Finished(dst) => Block(DownStart(Finished(), N1()), VectorAt(dst, Top(), N1())) .
saveRecord = AfterCall(site, live, k, dst) => Block(DownStart(AfterCall(), Plus(N3(), size(live))),
    Sd(site, A(), N8()), Nested(live, N4(), N16()), Sd(k, A(), N24()), VectorAt(dst, Top(), N4())) .
saveRecord = AfterRead(site, start, mark, live, k, dst) => Block(DownStart(AfterRead(), Plus(N5(), size(live))),
    Sd(site, A(), N8()), Sd(start, A(), N16()), Sd(mark, A(), N24()), Nested(live, N6(), N32()),
    Sd(k, A(), N40()), VectorAt(dst, Top(), N6())) .
saveRecord = AfterRepeat(site, start, mark, base, pos, live, k, dst) => Block(DownStart(AfterRepeat(), Plus(N7(), size(live))),
    Sd(site, A(), N8()), Sd(start, A(), N16()), Sd(mark, A(), N24()), Sd(base, A(), N32()), Sd(pos, A(), N40()),
    Nested(live, N8(), N48()), Sd(k, A(), N56()), VectorAt(dst, Top(), N8())) .

select = Nested(live, n, offset) => Block(Addi(D(), Top(), n), VectorAt(B(), D(), Minus(size(live), N1())),
    Sd(B(), A(), offset), spill(cat(live, cons(Left(n, N3()), nil())))) .
spill = Fields(offset) => Block() .
spill = Fields(a, offset) => Sd(a, A(), offset) .
spill = Fields(a, b, offset) => Block(Sd(a, A(), offset), Sd(b, A(), Plus(offset, N8()))) .
spill = Fields(a, b, c, offset) => Block(Sd(a, A(), offset), Sd(b, A(), Plus(offset, N8())), Sd(c, A(), Plus(offset, N16()))) .

unpack = AfterCall(site, live, k) => Block(Ld(site, A(), N8()), Reload(live, N16()), Ld(k, A(), N24()),
    Addi(Top(), Top(), Plus(N3(), size(live)))) .
unpack = AfterRead(site, start, mark, live, k) => Block(Ld(site, A(), N8()), Ld(start, A(), N16()), Ld(mark, A(), N24()),
    Reload(live, N32()), Ld(k, A(), N40()), Addi(Top(), Top(), Plus(N5(), size(live)))) .
unpack = AfterRepeat(site, start, mark, base, pos, live, k) => Block(Ld(site, A(), N8()), Ld(start, A(), N16()), Ld(mark, A(), N24()),
    Ld(base, A(), N32()), Ld(pos, A(), N40()), Reload(live, N48()), Ld(k, A(), N56()), Addi(Top(), Top(), Plus(N7(), size(live)))) .
select = Reload(live, offset) => reload(cat(live, cons(offset, nil()))) .
reload = Fields(offset) => Block() .
reload = Fields(a, offset) => Block(Ld(B(), A(), offset), Index(B(), B()), Ld(a, B(), N0())) .
reload = Fields(a, b, offset) => Block(Ld(B(), A(), offset), Index(B(), B()), Ld(a, B(), N0()), Ld(b, B(), N8())) .
reload = Fields(a, b, c, offset) => Block(Ld(B(), A(), offset), Index(B(), B()), Ld(a, B(), N0()), Ld(b, B(), N8()), Ld(c, B(), N16())) .

# PC and label refer to byte offsets. Low is relative to the preceding AUIPC.
relocate = Relative(label) => Minus(At(label), Here()) .
relocate = High(label) => Mask(Right(Plus(Minus(At(label), Here()), N2048()), N12()), N20()) .
relocate = Low(label) => Sign(Minus(At(label), Minus(Here(), N4())), N12()) .
construct = Cons(a, b, dst) => ordinary(Spread(a, b, Cons(), dst)) .
construct = Nil(dst) => ordinary(Spread(Nil(), dst)) .
# Persistent compiler state lives in scratch RAM, separate from emitted bytes.
# Scalar cells 0..7 hold PC, pool count, string bytes, native mode, op serial,
# reserved slot, rule list and catalog cursor.
var = Slot(i) => add(shl(n1(),n24()),shl(i,n3())) .
get = Slot(i) => load(var(Slot(i))) .
set = Slot(i,x) => put(var(Slot(i)),x) .
out = Base() => shl(n1(),n25()) .
pool = Base() => add(out(Base()),shl(n1(),n19())) .
directory = Base() => pick(get(Slot(n3())),shl(n1(),n13()),shl(n1(),n11())) .

# Separate 64 KiB hash tables for rules, fixed labels, literals, forms and registers.
# Values in a fresh workspace are zero. A key in memory is always Text.
slot = Key(page,s) => probe(Probe(add(shl(n1(),n24()),shl(page,n16())),s,
    band(add(add(shl(octet(s,n0()),n4()),shl(octet(s,sub(size(s),n1())),n2())),
    add(shl(size(s),n7()),octet(s,shr(size(s),n1())))),sub(shl(n1(),n12()),n1())),n0())) .
probe = Probe(base,s,k,tries) => inspectKey(Entry(base,s,k,tries,add(base,shl(k,n4())))) .
inspectKey = Entry(base,s,k,tries,p) => keyCase(pick(eq(load(p),n0()),
    Fresh(p,s),Occupied(base,s,k,tries,p))) .
keyCase = Fresh(p,s) => seq(put(p,s),add(p,n8())) .
keyCase = Occupied(base,s,k,tries,p) => keyCase(pick(same(load(p),s),Found(p),
    Again(base,s,k,tries))) .
keyCase = Found(p) => add(p,n8()) .
keyCase = Again(base,s,k,tries) => probe(Probe(base,s,band(add(k,n1()),sub(shl(n1(),n12()),n1())),
    ensure(lt(tries,shl(n1(),n12())),add(tries,n1())))) .
# The empty text is an actual parser literal. Give it a separate slot.
key = Key(page,s) => lookupKey(pick(size(s),Nonempty(page,s),EmptyKey(page))) .
lookupKey = Nonempty(page,s) => slot(Key(page,s)) .
lookupKey = EmptyKey(page) => var(Slot(add(n64(),page))) .
define = Def(p,v) => put(p,ensure(eq(load(p),n0()),v)) .
need = Ref(p) => ensure(load(p),load(p)) .
entry = Name(s) => need(Ref(slot(Key(n1(),s)))) .
# Indexed labels occupy distinct ranges. Named labels use the second table.
site = Site(x) => site(pick(eq(typeOf(x),n0()),Indexed(x),NamedSite(x))) .
site = Indexed(i) => add(shl(n18(),n20()),shl(ensure(lt(i,shl(n1(),n17())),i),n3())) .
site = NamedSite(x) => slot(Key(n2(),head(x))) .
mark = Label(x) => define(Def(site(Site(x)),add(get(Slot(n0())),n1()))) .
address = At(x) => sub(need(Ref(site(Site(x)))),n1()) .
# Store (form, instruction) for the second pass. The first pass fixes widths.
record = PC(pc) => add(shl(n20(),n20()),shl(pc,n2())) .
issue = Ins(f,x,pc) => seq(ensure(lt(pc,shl(n1(),n19())),pc),
    seq(put(record(PC(pc)),f),seq(put(add(record(PC(pc)),n8()),x),set(Slot(n0(),add(pc,n4())))))) .

# Every constructor and operation below runs in the compiler itself.
lower = Lower(x) => lowerCase(pick(same(head(x),head(Block())),Group(rest(x)),SingleOp(x))) .
lowerCase = Group(xs) => blocks(split(xs)) .
lowerCase = SingleOp(x) => lowerCase(pick(same(head(x),head(Label())),BindSite(x),Classify(x))) .
lowerCase = BindSite(x) => mark(x) .
lowerCase = Classify(x) => lowerCase(Decide(x,load(slot(Key(n4(),head(x)))))) .
lowerCase = Decide(x,f) => lowerCase(pick(f,Real(x,f),Pseudo(x))) .
lowerCase = Real(x,f) => issue(Ins(f,x,get(Slot(n0())))) .
lowerCase = Pseudo(x) => lower(Lower(select(x))) .
blocks = Nil() => n0() .
blocks = Cons(x,xs) => seq(lower(Lower(x)),blocks(split(xs))) .
generate = Fact(x) => lower(Lower(gen(x))) .

# Intern the first occurrence in instruction order. Slots 0 and 1 encode tags.
literal = LiteralKey(x) => intern(Intern(pick(eq(typeOf(x),n1()),TextValue(x),AtomValue(x)))) .
intern = Intern(v) => intern(rawKey(v)) .
rawKey = TextValue(s) => InternText(s,key(Key(n3(),s))) .
rawKey = AtomValue(x) => rawKey(TextValue(head(x))) .
intern = InternText(s,p) => intern(pick(load(p),Existing(load(p)),NewLiteral(s,p,get(Slot(n1())),get(Slot(n2()))))) .
intern = Existing(offset) => offset .
intern = NewLiteral(s,p,count,pos) => intern(Allocate(s,p,count,pos,shl(add(count,n2()),n3()))) .
intern = Allocate(s,p,count,pos,offset) =>
    seq(ensure(lt(offset,directory(Base())),offset),
    seq(ensure(lt(add(pos,size(s)),shl(n56(),n10())),pos),
    seq(put(add(pool(Base()),offset),bor(shl(n1(),n62()),bor(shl(size(s),n32()),pos))),
    seq(copyText(CopyBytes(s,n0(),add(add(pool(Base()),directory(Base())),pos))),
    seq(set(Slot(n1(),add(count,n1()))),seq(set(Slot(n2(),add(pos,size(s)))),put(p,offset))))))) .
copyText = CopyBytes(s,i,p) => copyText(pick(lt(i,size(s)),TransferByte(s,i,p),Done())) .
copyText = Done() => n0() .
copyText = TransferByte(s,i,p) => seq(byte(add(p,i),octet(s,i)),copyText(CopyBytes(s,add(i,n1()),p))) .
# Form(name, parameters, packing expression) -> fixed bits and a list of cuts.
# Stack-free planning of the word expressions generated by the 61 rules.
binary = Bits(s) => binary(ParseBits(s,n0(),n0())) .
binary = ParseBits(s,i,v) => binary(pick(eq(i,size(s)),ValueOf(v),BitStep(s,i,v))) .
binary = BitStep(s,i,v) => binary(ParseBits(s,add(i,n1()),add(shl(v,n1()),sub(octet(s,i),n48())))) .
binary = ValueOf(v) => v .
ones = Width(w) => sub(shl(n1(),w),n1()) .
index = Find(xs,k) => index(Seek(xs,k,n0())) .
index = Seek(xs,k,i) => index(TestName(xs,k,i,nth(xs,ensure(lt(i,size(xs)),i)))) .
index = TestName(xs,k,i,item) => index(pick(same(nth(item,n1()),k),Got(i),Seek(xs,k,add(i,n1())))) .
index = Got(i) => i .

# Scratch slots 10..12 are source masks, 13 is the ordered list of disjoint cuts.
form = Form(name,args,code) => seq(set(Slot(n10(),n0())),seq(set(Slot(n11(),n0())),
    seq(set(Slot(n12(),n0())),seq(set(Slot(n13(),nil())),
    plan(Plan(name,args,code,n32(),n0())))))) .
plan = Plan(name,args,ops,left,fixed) => planOp(cat(head(ops),cons(Context(name,args,rest(ops),left,fixed),nil()))) .
planOp = Const(bits,ctx) => fixedPart(Part(ctx,binary(Bits(bits)),size(bits))) .
fixedPart = Part(ctx,v,w) => fixedPart(cat(ctx,cons(v,cons(w,nil())))) .
fixedPart = Context(name,args,ops,left,fixed,v,w) => plan(Plan(name,args,ops,
    ensure(lt(w,add(left,n1())),sub(left,w)),bor(fixed,shl(v,sub(left,w))))) .
planOp = Load(k,ctx) => sourcePart(cat(ctx,cons(k,nil()))) .
sourcePart = Context(name,args,ops,left,fixed,k) =>
    cutPart(cat(head(ops),cons(index(Find(args,k)),cons(Context(name,args,rest(ops),left,fixed),nil())))) .
cutPart = Cut(hi,lo,i,ctx) => cutPart(Place(ctx,i,lo,add(sub(ensure(band(lt(hi,n32()),lt(lo,add(hi,n1()))),hi),lo),n1()))) .
cutPart = Place(ctx,i,lo,w) => cutPart(PlaceMask(ctx,i,lo,w,ones(Width(w)),add(n10(),i))) .
cutPart = PlaceMask(ctx,i,lo,w,m,k) => seq(set(Slot(k,ensure(eq(band(get(Slot(k)),shl(m,lo)),n0()),
    bor(get(Slot(k)),shl(m,lo))))),placeCut(cat(ctx,cons(i,cons(lo,cons(m,cons(w,nil()))))))) .
placeCut = Context(name,args,ops,left,fixed,i,lo,m,w) =>
    seq(set(Slot(n13(),cons(Run(i,lo,m,sub(left,w)),get(Slot(n13()))))),
    plan(Plan(name,args,ops,ensure(lt(w,add(left,n1())),sub(left,w)),fixed))) .
planOp = Join(count,ctx) => endForm(ctx) .
endForm = Context(name,args,ops,left,fixed) => define(Def(slot(Key(n4(),name)),
    ensure(eq(add(size(ops),left),n0()),Layout(size(args),fixed,get(Slot(n13())),
    get(Slot(n10())),get(Slot(n11())),get(Slot(n12())))))) .

# Resolve symbolic expressions with 64-bit two's-complement arithmetic.
scalar = Scalar(x,pc) => scalarCase(pick(eq(typeOf(x),n0()),Immediate(x),Expression(x,pc))) .
scalarCase = Immediate(v) => v .
scalarCase = Expression(x,pc) => scalarCase(pick(eq(size(x),n1()),Constant(head(x),pc),Operation(x,pc))) .
scalarCase = Constant(name,pc) => scalarCase(pick(same(name,head(Here())),Immediate(pc),DecimalName(name))) .
scalarCase = DecimalName(name) => signedName(SignName(octet(name,n0()),number(rest(name)))) .
signedName = SignName(c,n) => ensure(bor(eq(c,n77()),eq(c,n78())),pick(eq(c,n77()),sub(n0(),n),n)) .
scalarCase = Operation(x,pc) => scalarCase(pick(eq(size(x),n2()),Unary(x,pc),Binary(x,pc))) .
scalarCase = Unary(x,pc) => unary(cat(x,cons(pc,nil()))) .
unary = At(label,pc) => address(At(label)) .
unary = PoolOffset(symbol,pc) => literal(LiteralKey(symbol)) .
unary = Relative(label,pc) => scalar(Scalar(relocate(Relative(label)),pc)) .
unary = High(label,pc) => scalar(Scalar(relocate(High(label)),pc)) .
unary = Low(label,pc) => scalar(Scalar(relocate(Low(label)),pc)) .
scalarCase = Binary(x,pc) => calc(cons(head(x),cons(scalar(Scalar(nth(x,n1()),pc)),
    cons(scalar(Scalar(nth(x,n2()),pc)),nil())))) .
calc = Plus(a,b) => add(a,b) .
calc = Minus(a,b) => sub(a,b) .
calc = Left(a,b) => shl(a,b) .
calc = Right(a,b) => shr(a,b) .
calc = Mask(a,b) => band(a,ones(Width(b))) .
calc = Sign(a,b) => extend(Extend(a,shl(n1(),sub(b,n1())))) .
extend = Extend(a,sign) => sub(band(add(a,sign),sub(shl(sign,n1()),n1())),sign) .

# Masks include the implicit zero of B and J displacements.
operand = Arg(v,mask,pc) => argument(pick(eq(mask,n31()),Register(v),NumberArg(v,mask,pc))) .
argument = Register(x) => sub(need(Ref(slot(Key(n5(),head(x))))),n1()) .
argument = NumberArg(x,m,pc) => validate(Checked(scalar(Scalar(x,pc)),m)) .
validate = Checked(v,m) => validate(pick(bor(eq(m,n63()),eq(m,ones(Width(n20())))),Unsigned(v,m),Signed(v,m))) .
validate = Unsigned(v,m) => ensure(lt(v,add(m,n1())),v) .
validate = Signed(v,m) => validate(RangeCheck(v,m,shr(add(m,n2()),n1()))) .
validate = RangeCheck(v,m,sign) => ensure(band(lt(add(v,sign),shl(sign,n1())),eq(band(v,sub(sub(shl(sign,n1()),n1()),m)),n0())),v) .

# Resolve operands once, even if a source field appears in several slices.
pack = PackWord(f,x,pc) => pack(cat(f,cons(rest(x),cons(pc,nil())))) .
pack = Layout(n,fixed,runs,a,b,c,args,pc) =>
    seq(ensure(eq(n,size(args)),n),packArgs(pick(n,First(fixed,runs,a,b,c,args,pc),Packed(fixed)))) .
packArgs = Packed(fixed) => fixed .
packArgs = First(f,r,a,b,c,x,p) => packArgs(Second(f,r,operand(Arg(head(x),a,p)),b,c,rest(x),p)) .
packArgs = Second(f,r,a,b,c,x,p) => packArgs(pick(size(x),MoreArgs(f,r,a,b,c,x,p),ApplyCuts(f,r,a,n0(),n0()))) .
packArgs = MoreArgs(f,r,a,b,c,x,p) => packArgs(Third(f,r,a,operand(Arg(head(x),b,p)),c,rest(x),p)) .
packArgs = Third(f,r,a,b,c,x,p) => packArgs(pick(size(x),Last(f,r,a,b,c,x,p),ApplyCuts(f,r,a,b,n0()))) .
packArgs = Last(f,r,a,b,c,x,p) => packArgs(ApplyCuts(f,r,a,b,operand(Arg(head(x),c,p)))) .
packArgs = ApplyCuts(f,r,a,b,c) => cuts(Cuts(f,r,Args(a,b,c))) .
cuts = Cuts(v,r,args) => cuts(pick(size(r),TakeCut(v,r,args),Complete(v))) .
cuts = Complete(v) => v .
cuts = TakeCut(v,r,args) => cuts(Cuts(bor(v,cutValue(cat(head(r),cons(args,nil())))),rest(r),args)) .
cutValue = Run(i,lo,mask,to,args) => shl(band(shr(nth(args,add(i,n1())),lo),mask),to) .
# Divide large spans so the seed interpreter never needs one frame per word.
encode = Span(lo,hi) => encode(pick(lt(sub(hi,lo),n128()),Small(lo,hi),
    Divide(lo,band(shr(add(lo,hi),n1()),sub(n0(),n4())),hi))) .
encode = Divide(lo,m,hi) => seq(encode(Span(lo,m)),encode(Span(m,hi))) .
encode = Small(lo,hi) => encode(pick(lt(lo,hi),EmitOne(lo,hi,record(PC(lo))),Done())) .
encode = Done() => n0() .
encode = EmitOne(pc,hi,p) => seq(word(add(out(Base()),pc),pack(PackWord(load(p),load(add(p,n8())),pc))),
    encode(Small(add(pc,n4()),hi))) .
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
# compile is the old Image producer. build consumes that Image in the guest.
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
# Effects are sequenced left to right. The arguments of pick are strict.
intrinsic = add() => Add(Value(),V0(),V1()) .
intrinsic = sub() => Sub(Value(),V0(),V1()) .
intrinsic = shl() => Sll(Value(),V0(),V1()) .
intrinsic = shr() => Srl(Value(),V0(),V1()) .
intrinsic = band() => And(Value(),V0(),V1()) .
intrinsic = bor() => Or(Value(),V0(),V1()) .
intrinsic = lt() => Sltu(Value(),V0(),V1()) .
intrinsic = eq() => Block(Xor(Value(),V0(),V1()),Sltiu(Value(),Value(),N1())) .
intrinsic = same() => Call(SameText()) .
intrinsic = pick() => Block(Sltu(A(),Zero(),V0()),Sub(A(),Zero(),A()),Xor(B(),V1(),V2()),
    And(A(),A(),B()),Xor(Value(),A(),V2())) .
intrinsic = ensure() => Block(Eq(V0(),Zero(),Invalid()),Move(Value(),V1())) .
intrinsic = seq() => Move(Value(),V1()) .
intrinsic = load() => Ld(Value(),V0(),N0()) .
intrinsic = put() => Block(Sd(V1(),V0(),N0()),Move(Value(),V1())) .
intrinsic = byte() => Block(Sb(V1(),V0(),N0()),Move(Value(),V1())) .
intrinsic = word() => Block(Sw(V1(),V0(),N0()),Move(Value(),V1())) .
intrinsic = nil() => Empty(Value()) .
intrinsic = size() => Length(Value(),V0()) .
intrinsic = typeOf() => Srli(Value(),V0(),N62()) .
intrinsic = number() => Block(Move(D(),V0()),Call(Number())) .
intrinsic = cons() => Block(Single(D(),V0()),Move(E(),V1()),Call(Cat())) .
intrinsic = cat() => Block(Move(D(),V0()),Move(E(),V1()),Call(Cat())) .
intrinsic = split() => Block(Move(D(),V0()),Call(Split())) .
intrinsic = head() => Block(Address(A(),V0()),Ld(Value(),A(),N0())) .
intrinsic = nth() => Block(Add(A(),V0(),V1()),Address(A(),A()),Ld(Value(),A(),N0())) .
intrinsic = octet() => Block(Add(A(),V0(),V1()),ByteAddress(A(),A()),Lbu(Value(),A(),N0())) .
intrinsic = rest() => Block(Li(A(),N1()),Slli(A(),A(),N32()),Sub(Value(),V0(),A()),Addi(Value(),Value(),N1())) .
# No CRT. Linux RV64 ABI read, write and exit. The complete file is built
# into a zero-initialized region and only submitted after all passes succeed.
failure = Mode(native) => pick(native,Jump(Failed()),Stop()) .
startup = Bare() => n0() .
startup = Linux() => seq(set(Slot(n0(),shl(n1(),n12()))),lower(Lower(Block(
    Li(B0(),N1()),Slli(B0(),B0(),N20()),Move(B1(),B0()),
    Li(B2(),N1()),Slli(B2(),B2(),N22()),
    Label(ReadAgain()),Ge(B1(),B2(),IoError()),
    Li(Input(),N0()),Move(Pos(),B1()),Sub(Start(),B2(),B1()),Li(Site(),N63()),Ecall(),
    Lt(Start(),Input(),IoError()),Eq(Input(),Zero(),ReadDone()),Add(B1(),B1(),Input()),Jump(ReadAgain()),
    Label(ReadDone()),Li(Pool(),N9()),Slli(Pool(),Pool(),N16()),
    Li(Bytes(),N1()),Slli(Bytes(),Bytes(),N13()),Add(Bytes(),Pool(),Bytes()),
    Li(Cells(),N1()),Slli(Cells(),Cells(),N26()),Move(Free(),Zero()),Move(Temp(),B2()),
    Slli(ScratchLimit(),Temp(),N1()),Li(Top(),N1()),Slli(Top(),Top(),N25()),
    Sub(A(),B0(),Bytes()),Sub(B(),B1(),B0()),Li(H(),N1()),Slli(H(),H(),N62()),
    Slli(B(),B(),N32()),Or(Input(),A(),B()),Or(Input(),Input(),H()),Jump(Origin()),
    Label(WriteResult()),Slli(B1(),Value(),N32()),Srli(B1(),B1(),N32()),
    Li(B0(),N1()),Slli(B0(),B0(),N25()),
    Label(WriteAgain()),Li(Input(),N1()),Move(Pos(),B0()),Move(Start(),B1()),Li(Site(),N64()),Ecall(),
    Eq(Input(),Zero(),IoError()),Lt(B1(),Input(),IoError()),Add(B0(),B0(),Input()),Sub(B1(),B1(),Input()),
    Ne(B1(),Zero(),WriteAgain()),Li(Input(),N0()),Jump(Exit()),
    Label(IoError()),Li(Status(),N4()),Label(Failed()),Move(Input(),Status()),
    Label(Exit()),Li(Site(),N93()),Ecall(),Stop())))) .

# ELF64 little-endian ET_EXEC, entry 0x11000. Separate RX, R and RW loads.
header = Bare() => n0() .
header = Elf(end,len) => header(Records(out(Base()),shl(n1(),n16()),end,len)) .
header = Records(p,base,end,len) =>
    seq(ident(Ident(p,add(base,shl(n1(),n12())))),
    seq(segment(Segment(add(p,n64()),n5(),n0(),base,end,end)),
    seq(segment(Segment(add(p,n120()),n4(),shl(n1(),n19()),shl(n9(),n16()),len,len)),
    segment(Segment(add(p,n176()),n6(),n0(),shl(n1(),n20()),n0(),shl(n319(),n20())))))) .
ident = Ident(p,entry) => seq(word(p,bor(bor(n127(),shl(n69(),n8())),bor(shl(n76(),n16()),shl(n70(),n24())))),
    seq(word(add(p,n4()),n65794()),seq(word(add(p,n16()),bor(n2(),shl(n243(),n16()))),
    seq(word(add(p,n20()),n1()),seq(put(add(p,n24()),entry),seq(put(add(p,n32()),n64()),
    seq(word(add(p,n52()),bor(n64(),shl(n56(),n16()))),word(add(p,n56()),n3())))))))) .
segment = Segment(p,flags,offset,va,filesz,memsz) => seq(word(p,n1()),seq(word(add(p,n4()),flags),
    seq(put(add(p,n8()),offset),seq(put(add(p,n16()),va),seq(put(add(p,n24()),va),
    seq(put(add(p,n32()),filesz),seq(put(add(p,n40()),memsz),put(add(p,n48()),shl(n1(),n12()))))))))) .
# Symbolic locations of the current machine. Status aliases H at the exit.
reg = Zero() => 00000 .
reg = Link() => 00001 .
reg = Pool() => 00010 .
reg = Bytes() => 00011 .
reg = Cells() => 00100 .
reg = ScratchLimit() => 00101 .
reg = Free() => 00110 .
reg = Temp() => 00111 .
reg = K() => 01000 .
reg = Top() => 01001 .
reg = Input() => 01010 .
reg = Pos() => 01011 .
reg = Start() => 01100 .
reg = Mark() => 01101 .
reg = Base() => 01110 .
reg = Value() => 01111 .
reg = Ok() => 10000 .
reg = Site() => 10001 .
reg = B0() => 10010 .
reg = B1() => 10011 .
reg = B2() => 10100 .
reg = V0() => 10101 .
reg = V1() => 10110 .
reg = V2() => 10111 .
reg = A() => 11000 .
reg = B() => 11001 .
reg = C() => 11010 .
reg = D() => 11011 .
reg = E() => 11100 .
reg = F() => 11101 .
reg = G() => 11110 .
reg = H() => 11111 .
reg = Status() => 11111 .
# RV64I subset. word and effect share a signature. All operands read the old state.
word = Add(d, a, b) => [0000000 b[4:0] a[4:0] 000 d[4:0] 0110011] .
effect = Add(d, a, b)    => Write(d, Plus(Reg(a), Reg(b))) .
word = Sub(d, a, b) => [0100000 b[4:0] a[4:0] 000 d[4:0] 0110011] .
effect = Sub(d, a, b)    => Write(d, Minus(Reg(a), Reg(b))) .
word = Or(d, a, b) => [0000000 b[4:0] a[4:0] 110 d[4:0] 0110011] .
effect = Or(d, a, b)     => Write(d, Union(Reg(a), Reg(b))) .
word = Addi(d, a, i) => [i[11:0] a[4:0] 000 d[4:0] 0010011] .
effect = Addi(d, a, i)   => Write(d, Plus(Reg(a), Sign(i, W12()))) .
word = Sltiu(d, a, i) => [i[11:0] a[4:0] 011 d[4:0] 0010011] .
effect = Sltiu(d, a, i)  => Write(d, Below(Reg(a), Sign(i, W12()))) .
word = Slli(d, a, i) => [000000 i[5:0] a[4:0] 001 d[4:0] 0010011] .
effect = Slli(d, a, i)   => Write(d, Left(Reg(a), i)) .
word = Srli(d, a, i) => [000000 i[5:0] a[4:0] 101 d[4:0] 0010011] .
effect = Srli(d, a, i)   => Write(d, Right(Reg(a), i)) .
word = Lbu(d, a, i) => [i[11:0] a[4:0] 100 d[4:0] 0000011] .
effect = Lbu(d, a, i)    => Write(d, Byte(Plus(Reg(a), Sign(i, W12())))) .
word = Ld(d, a, i) => [i[11:0] a[4:0] 011 d[4:0] 0000011] .
effect = Ld(d, a, i)     => Write(d, Word64(Plus(Reg(a), Sign(i, W12())))) .
word = Sd(b, a, i) => [i[11:5] b[4:0] a[4:0] 011 i[4:0] 0100011] .
effect = Sd(b, a, i)     => Store(Plus(Reg(a), Sign(i, W12())), Reg(b)) .
word = Beq(a, b, i) => [i[12] i[10:5] b[4:0] a[4:0] 000 i[4:1] i[11] 1100011] .
effect = Beq(a, b, i)    => Branch(Equal(Reg(a), Reg(b)), Plus(Here(), Sign(i, W13()))) .
word = Bne(a, b, i) => [i[12] i[10:5] b[4:0] a[4:0] 001 i[4:1] i[11] 1100011] .
effect = Bne(a, b, i)    => Branch(Different(Reg(a), Reg(b)), Plus(Here(), Sign(i, W13()))) .
word = Bltu(a, b, i) => [i[12] i[10:5] b[4:0] a[4:0] 110 i[4:1] i[11] 1100011] .
effect = Bltu(a, b, i)   => Branch(Below(Reg(a), Reg(b)), Plus(Here(), Sign(i, W13()))) .
word = Bgeu(a, b, i) => [i[12] i[10:5] b[4:0] a[4:0] 111 i[4:1] i[11] 1100011] .
effect = Bgeu(a, b, i)   => Branch(AtLeast(Reg(a), Reg(b)), Plus(Here(), Sign(i, W13()))) .
word = Jal(d, i) => [i[20] i[10:1] i[11] i[19:12] d[4:0] 1101111] .
effect = Jal(d, i)       => Link(d, Plus(Here(), Sign(i, W21()))) .
word = Jalr(d, a, i) => [i[11:0] a[4:0] 000 d[4:0] 1100111] .
effect = Jalr(d, a, i)   => Link(d, ClearLow(Plus(Reg(a), Sign(i, W12())))) .
word = Auipc(d, i) => [i[19:0] d[4:0] 0010111] .
effect = Auipc(d, i)     => Write(d, Plus(Here(), Left(Sign(i, W20()), W12()))) .
word = Ebreak() => [000000000001 00000 000 00000 1110011] .
effect = Ebreak()        => Stop() .
# Additional RV64I forms used by the self-hosted back end.
word = And(d,a,b) => [0000000 b[4:0] a[4:0] 111 d[4:0] 0110011] .
word = Xor(d,a,b) => [0000000 b[4:0] a[4:0] 100 d[4:0] 0110011] .
word = Sll(d,a,b) => [0000000 b[4:0] a[4:0] 001 d[4:0] 0110011] .
word = Srl(d,a,b) => [0000000 b[4:0] a[4:0] 101 d[4:0] 0110011] .
word = Sltu(d,a,b) => [0000000 b[4:0] a[4:0] 011 d[4:0] 0110011] .
word = Sw(b,a,i) => [i[11:5] b[4:0] a[4:0] 010 i[4:0] 0100011] .
word = Sb(b,a,i) => [i[11:5] b[4:0] a[4:0] 000 i[4:0] 0100011] .
word = Ecall() => [00000000000000000000000001110011] .

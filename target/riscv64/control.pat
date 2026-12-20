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
    Address(A(), Input()), CellRead(B(), A(), N0()), Literal(C(), tag), Ne(B(), C(), next),
    Move(Mark(), Free()), Move(Base(), Temp())) .
gen = Miss(here, next) => Block(Label(here), Move(Free(), Mark()), Move(Temp(), Base()),
    Move(Pos(), Start()), Jump(next)) .

# Text matching and static Item offsets. No dynamic rule numbers.
gen = Item(offset) => Block(Address(A(), Input()), CellRead(Value(), A(), offset)) .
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
    Jump(target), Label(site), Move(F(), Pos()),
    restore(AfterRepeat(Site(), Start(), Mark(), Base(), Pos(), live, K())),
    Sub(Base(), ScratchLimit(), Base()), Eq(Ok(), Zero(), finish), Ge(Pos(), F(), Invalid()),
    Move(Pos(), F()), Ge(Temp(), ScratchLimit(), Exhausted()),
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

gen = Deliver() => Block(Label(Deliver()), Address(A(), K()), CellRead(B(), A(), N0()),
    Literal(C(), Parsed()), Eq(B(), C(), RootParsed()),
    Literal(C(), Finished()), Eq(B(), C(), RootFinished()),
    Literal(C(), AfterCall()), Eq(B(), C(), Resume()),
    Literal(C(), AfterRead()), Eq(B(), C(), Resume()),
    Literal(C(), AfterRepeat()), Ne(B(), C(), Invalid()),
    Label(Resume()), CellRead(Site(), A(), N8()), Adr(B(), Origin()), Add(Site(), Site(), B()), Indirect(Site()),
    Label(RootParsed()), Eq(Ok(), Zero(), Reject()), Addi(Top(), Top(), N1()), Jump(Parsed()),
    Label(RootFinished()), Eq(Ok(), Zero(), Invalid()), Addi(Top(), Top(), N1()), Jump(Finished())) .

# Resume Sites are byte offsets in the code space.
relative = At(site) => Block(Adr(Site(), site), Adr(A(), Origin()), Sub(Site(), Site(), A())) .

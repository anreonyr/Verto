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

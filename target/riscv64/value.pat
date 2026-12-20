# A view holds a length and a logical Cell index. Placement belongs to the target.
gen = Size(x) => Length(x, x) .
gen = Nil(x) => Empty(x) .
gen = Split(x) => Block(Move(D(), x), Call(Split()), Move(x, Value())) .
gen = Number(x) => Block(Move(D(), x), Call(Number()), Move(x, Value())) .
gen = Cons(x, y) => Block(Move(D(), x), Move(E(), y), Call(Prepend()), Move(x, Value())) .

gen = Values() => Block(
    Label(Split()), Length(E(), D()), Eq(E(), Zero(), SplitEmpty()),
    Address(A(), D()), CellRead(F(), A(), N0()), Li(B(), N1()), Slli(B(), B(), N32()),
    Sub(D(), D(), B()), Addi(D(), D(), N1()),
    Pack(Up(), Value(), Cons(F(), D())), Ret(),
    Label(SplitEmpty()), Pack(Up(), Value(), Nil()), Ret(),

    Label(Number()), ByteAddress(E(), D()), Length(F(), D()), Add(F(), E(), F()),
    Move(Value(), Zero()), Label(Decimal()), Ge(E(), F(), DecimalEnd()),
    Lbu(A(), E(), N0()), Addi(A(), A(), M48()), Slli(B(), Value(), N3()),
    Slli(C(), Value(), N1()), Add(Value(), B(), C()), Add(Value(), Value(), A()),
    Srli(B(), Value(), N32()), Ne(B(), Zero(), Invalid()),
    Addi(E(), E(), N1()), Jump(Decimal()), Label(DecimalEnd()), Ret(),

    # Prepend stores the one new element directly. Only the tail is copied.
    Label(Prepend()), Length(F(), E()), Addi(F(), F(), N1()),
    Add(B(), Free(), F()), Lt(Top(), B(), Exhausted()),
    Vector(Value(), Free(), F()), Index(A(), Free()), Move(Free(), B()),
    CellWrite(D(), A(), N0()), Addi(A(), A(), N8()), Address(D(), E()), Index(B(), Free()),
    Label(TailNext()), Ge(A(), B(), Filled()), CellRead(C(), D(), N0()), CellWrite(C(), A(), N0()),
    Addi(D(), D(), N8()), Addi(A(), A(), N8()), Jump(TailNext()),

    # Repetition already accumulated one contiguous span in the parser scratch area.
    Label(Collect()), Move(D(), Base()), Sub(F(), Temp(), D()), Move(Temp(), Base()),
    Srli(F(), F(), N3()), Add(B(), Free(), F()), Lt(Top(), B(), Exhausted()),
    Vector(Value(), Free(), F()), Index(A(), Free()), Move(Free(), B()),
    Index(B(), Free()),
    Label(FillNext()), Ge(A(), B(), Filled()), Ld(C(), D(), N0()), CellWrite(C(), A(), N0()),
    Addi(D(), D(), N8()), Addi(A(), A(), N8()), Jump(FillNext()), Label(Filled()), Ret()) .

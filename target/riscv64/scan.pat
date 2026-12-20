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

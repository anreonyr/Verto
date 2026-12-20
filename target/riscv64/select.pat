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

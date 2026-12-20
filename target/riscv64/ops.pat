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

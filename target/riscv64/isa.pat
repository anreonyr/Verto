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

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

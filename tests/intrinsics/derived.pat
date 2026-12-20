# Executable V0 back-end replacements. Arguments are evaluated once before
# entering each clause. Layout-dependent equations are deliberately visible.
deriveSeq = Both(a,b) => b .
deriveEq = CompareBits(a,b) => lt(sub(a,b),n1()) .
deriveHead = First(v) => nth(v,n0()) .
deriveTypeOf = KindBits(v) => shr(v,n62()) .
deriveSize = LengthBits(v) => shr(shl(v,n2()),n34()) .
deriveNil = EmptyVector() => shl(n2(),n62()) .
deriveRest = ViewTail(v) => add(sub(v,shl(n1(),n32())),n1()) .
derivePick = Alternatives(c,y,n) => bor(band(sub(n0(),lt(n0(),c)),y),band(sub(lt(n0(),c),n1()),n)) .
deriveEnsure = Required(c,v) => accepted(pick(c,PassValue(v),NoValue())) .
accepted = PassValue(v) => v .
deriveSplit = Uncons(v) => unconsCase(pick(size(v),NonemptyView(v),EmptyView())) .
unconsCase = EmptyView() => Nil() .
unconsCase = NonemptyView(v) => Cons(head(v),rest(v)) .
deriveNumber = DecimalBytes(s) => decimalLoop(Acc(s,n0())) .
decimalLoop = Acc(s,a) => decimalLoop(pick(size(s),Digit(s,a),DecimalDone(a))) .
decimalLoop = DecimalDone(a) => a .
decimalLoop = Digit(s,a) => decimalLoop(CheckDigit(rest(s),add(add(shl(a,n3()),shl(a,n1())),sub(octet(s,n0()),n48())))) .
decimalLoop = CheckDigit(s,a) => decimalLoop(Acc(s,ensure(eq(shr(a,n32()),n0()),a))) .
# Only the private, aligned, little-endian output buffer is in scope.
deriveWord = Store32(p,v) => seq(byte(p,v),seq(byte(add(p,n1()),shr(v,n8())),
    seq(byte(add(p,n2()),shr(v,n16())),seq(byte(add(p,n3()),shr(v,n24())),v)))) .
# Further substitutions depend on the V0 memory map and on private RAM.
deriveCons = Prepend(x,v) => cat(rest(Box(x)),v) .
deriveBor = UnionBits(a,b) => sub(add(a,b),band(a,b)) .
deriveNth = AtCell(v,i) => load(add(shl(n1(),n26()),shl(shr(shl(add(v,i),n32()),n32()),n3()))) .
deriveOctet = AtByte(s,i) => extractByte(ByteSite(add(add(shl(n9(),n16()),shl(n1(),n13())),shr(shl(add(s,i),n32()),n32())))) .
extractByte = ByteSite(p) => band(shr(load(sub(p,band(p,n7()))),shl(band(p,n7()),n3())),n255()) .
deriveByte = WriteByte(p,x) => updateByte(WriteAt(sub(p,band(p,n7())),shl(band(p,n7()),n3()),x)) .
updateByte = WriteAt(q,k,x) => seq(put(q,bor(band(load(q),sub(sub(n0(),n1()),shl(n255(),k))),shl(band(x,n255()),k))),x) .
deriveSame = TextPair(a,b) => textStep(pick(eq(a,b),TextTruth(n1()),CompareLength(a,b))) .
textStep = TextTruth(t) => t .
textStep = CompareLength(a,b) => textStep(pick(eq(size(a),size(b)),CompareSuffix(a,b),TextTruth(n0()))) .
textStep = CompareSuffix(a,b) => textStep(pick(size(a),CompareByte(a,b),TextTruth(n1()))) .
textStep = CompareByte(a,b) => textStep(pick(eq(octet(a,n0()),octet(b,n0())),CompareSuffix(rest(a),rest(b)),TextTruth(n0()))) .

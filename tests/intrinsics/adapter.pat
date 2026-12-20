# Test adapter. Decode four uint32 fields from a real frontend Image.
# The adapters, checks and source of the expected answers are outside patterns.pat.
build = Image(rows) => testMode(Mode(octet(nth(head(rows),n1()),n0()),rows)) .
testMode = Mode(c,rows) => testCase(pick(eq(c,n101()),StrictCase(),
    pick(eq(c,n111()),OverflowCase(),pick(eq(c,n100()),Details(),Samples(rows,n0()))))) .
testCase = StrictCase() => pick(n0(),ensure(n0(),n1()),n0()) .
testCase = OverflowCase() => number(rest(head(X4294967296()))) .
testCase = Samples(rows,k) => testCase(pick(size(rows),Sample(rows,k),FinishedTest(k))) .
testCase = FinishedTest(k) => k .
testCase = Sample(rows,k) => seq(sampleRow(cat(head(rows),cons(add(out(Base()),k),nil()))),
    testCase(Samples(rest(rows),add(k,n64())))) .
sampleRow = Code(a,pat,body,p) => sampleRow(Values(a,nth(pat,n1()),nth(pat,n2()),p)) .
sampleRow = Values(a,b,vars,p) => sampleRow(PairOfWords(toWord(HiLo(a,b)),
    toWord(HiLo(nth(head(vars),n1()),nth(nth(vars,n1()),n1()))),p)) .
toWord = HiLo(hi,lo) => bor(shl(number(rest(hi)),n32()),number(rest(lo))) .
sampleRow = PairOfWords(a,b,p) => report(Answers(p,
    zipWords(Zip(a,b,n64())),stepsOf(StepsOf(band(b,n63()),StartBits(toBits(InputBits(a,n64()))))))) .
report = Answers(p,z,s) =>
    seq(put(p,fromBits(sum0(z))),
    seq(put(add(p,n8()),fromBits(sum1(invertSecond(z)))),
    seq(put(add(p,n16()),fromBits(bothBits(z))),
    seq(put(add(p,n24()),fromBits(eitherBit(z))),
    seq(put(add(p,n32()),flag(equalBits(z))),
    seq(put(add(p,n40()),flag(borrow0(z))),
    seq(put(add(p,n48()),fromBits(leftSteps(s))),
    put(add(p,n56()),fromBits(rightSteps(s)))))))))) .
zipWords = Zip(a,b,n) => zipWords(pick(n,NextColumn(a,b,n),StopBits())) .
zipWords = StopBits() => EndBits() .
zipWords = NextColumn(a,b,n) => zipWords(Column(band(a,n1()),band(b,n1()),
    zipWords(Zip(shr(a,n1()),shr(b,n1()),sub(n,n1()))))) .
zipWords = Column(a,b,t) => pick(a,pick(b,P11(t),P10(t)),pick(b,P01(t),P00(t))) .
toBits = InputBits(a,n) => toBits(pick(n,NextBit(a,n),StopBits())) .
toBits = StopBits() => EndBits() .
toBits = NextBit(a,n) => toBits(Bit(band(a,n1()),toBits(InputBits(shr(a,n1()),sub(n,n1()))))) .
toBits = Bit(b,xs) => pick(b,I(xs),O(xs)) .
stepsOf = StepsOf(k,xs) => stepsOf(pick(k,StepsOf(sub(k,n1()),More(xs)),Ready(xs))) .
stepsOf = Ready(xs) => xs .
fromBits = EndBits() => n0() .
fromBits = O(t) => shl(fromBits(t),n1()) .
fromBits = I(t) => add(n1(),shl(fromBits(t),n1())) .
flag = TrueBit() => n1() .
flag = FalseBit() => n0() .
# Direct representation checks and visible order of effects.
testCase = Details() => seq(checkList(LinkList(n8(),LinkList(n9(),EmptyList()))),
    seq(checkFocus(OnLeft(OnRight(Leaf(n1()),Focus(n2(),n7())),Leaf(n3()))),
    seq(checkText(Texts(head(Xabc()),rest(head(XXabc())))),
    seq(checkSeq(VectorTest(cons(n1(),cons(n2(),nil())))),
    seq(checkChoice(AlternativesTest(n4(),n7())),checkMemory(Memory(out(Base())))))))) .
checkList = LinkList(x,xs) => seq(ensure(eq(listFirst(xs),n9()),n0()),
    seq(checkLength(listLength(xs)),seq(checkView(listView(xs)),checkEmpty(listTail(xs))))) .
checkLength = Successor(t) => endCount(t) .
endCount = EndCount() => n0() .
checkView = ItemAndTail(x,t) => ensure(eq(x,n9()),checkEmpty(t)) .
checkEmpty = EmptyList() => n0() .
checkFocus = OnLeft(x,r) => seq(ensure(eq(readFocus(OnLeft(x,r)),n2()),n0()),
    expectTree(writeFocus(OnLeft(x,r)))) .
expectTree = Fork(l,r) => seq(ensure(eq(getLeaf(r),n3()),n0()),expectLeft(l)) .
expectLeft = Fork(l,r) => ensure(eq(getLeaf(l),n1()),ensure(eq(getLeaf(r),n7()),n0())) .
getLeaf = Leaf(x) => x .
checkText = Texts(s,t) => seq(ensure(same(s,t),n0()),seq(ensure(eq(eq(s,t),n0()),n0()),
    seq(ensure(eq(typeOf(t),n1()),n0()),ensure(eq(octet(t,n3()),n99()),n0())))) .
checkSeq = VectorTest(v) => seq(ensure(eq(head(v),n1()),n0()),
    seq(ensure(eq(nth(v,n1()),n2()),n0()),seq(ensure(eq(size(rest(v)),n1()),n0()),
    seq(ensure(eq(size(cat(v,v)),n4()),n0()),seq(ensure(eq(typeOf(v),n2()),n0()),
    seq(ensure(eq(eq(rest(rest(v)),nil()),n0()),n0()),seq(emptyCase(split(nil())),twoCase(split(v))))))))) .
emptyCase = Nil() => n0() .
twoCase = Cons(x,t) => ensure(eq(x,n1()),ensure(eq(head(t),n2()),n0())) .
checkChoice = AlternativesTest(a,b) => seq(ensure(eq(chooseValue(On(a,b)),a),n0()),
    seq(ensure(eq(chooseValue(Off(a,b)),b),n0()),ensure(eq(secondValue(BothDone(a,b)),requireValue(On(b))),n0()))) .
checkMemory = Memory(p) => seq(ensure(eq(pick(n2(),put(p,n9()),put(p,n7())),n9()),n0()),
    seq(ensure(eq(load(p),n7()),n0()),seq(put(p,sub(n0(),n1())),
    seq(ensure(eq(word(p,add(shl(n1(),n32()),n5())),add(shl(n1(),n32()),n5())),n0()),
    seq(ensure(eq(byte(add(p,n1()),n260()),n260()),n0()),n8()))))) .

# No intrinsic calls in these clauses. Inputs are aligned low-bit-first
# columns Pab(xs) ending at EndBits. Results are O(xs) or I(xs).
sum0 = EndBits() => EndBits() .
sum0 = P00(xs) => O(sum0(xs)) .
sum0 = P01(xs) => I(sum0(xs)) .
sum0 = P10(xs) => I(sum0(xs)) .
sum0 = P11(xs) => O(sum1(xs)) .
sum1 = EndBits() => EndBits() .
sum1 = P00(xs) => I(sum0(xs)) .
sum1 = P01(xs) => O(sum1(xs)) .
sum1 = P10(xs) => O(sum1(xs)) .
sum1 = P11(xs) => I(sum1(xs)) .
invertSecond = EndBits() => EndBits() .
invertSecond = P00(xs) => P01(invertSecond(xs)) .
invertSecond = P01(xs) => P00(invertSecond(xs)) .
invertSecond = P10(xs) => P11(invertSecond(xs)) .
invertSecond = P11(xs) => P10(invertSecond(xs)) .

bothBits = EndBits() => EndBits() .
bothBits = P00(xs) => O(bothBits(xs)) .
bothBits = P01(xs) => O(bothBits(xs)) .
bothBits = P10(xs) => O(bothBits(xs)) .
bothBits = P11(xs) => I(bothBits(xs)) .
eitherBit = EndBits() => EndBits() .
eitherBit = P00(xs) => O(eitherBit(xs)) .
eitherBit = P01(xs) => I(eitherBit(xs)) .
eitherBit = P10(xs) => I(eitherBit(xs)) .
eitherBit = P11(xs) => I(eitherBit(xs)) .

equalBits = EndBits() => TrueBit() .
equalBits = P00(xs) => equalBits(xs) .
equalBits = P01(xs) => FalseBit() .
equalBits = P10(xs) => FalseBit() .
equalBits = P11(xs) => equalBits(xs) .
borrow0 = EndBits() => FalseBit() .
borrow0 = P00(xs) => borrow0(xs) .
borrow0 = P01(xs) => borrow1(xs) .
borrow0 = P10(xs) => borrow0(xs) .
borrow0 = P11(xs) => borrow0(xs) .
borrow1 = EndBits() => TrueBit() .
borrow1 = P00(xs) => borrow1(xs) .
borrow1 = P01(xs) => borrow1(xs) .
borrow1 = P10(xs) => borrow0(xs) .
borrow1 = P11(xs) => borrow1(xs) .

# More repeats a one-bit shift. Low bits come first.
leftSteps = StartBits(v) => v .
leftSteps = More(v) => O(trimHigh(leftSteps(v))) .
trimHigh = O(xs) => keepO(xs) .
trimHigh = I(xs) => keepI(xs) .
keepO = EndBits() => EndBits() .
keepO = O(xs) => O(keepO(xs)) .
keepO = I(xs) => O(keepI(xs)) .
keepI = EndBits() => EndBits() .
keepI = O(xs) => I(keepO(xs)) .
keepI = I(xs) => I(keepI(xs)) .
rightSteps = StartBits(v) => v .
rightSteps = More(v) => shiftOnce(rightSteps(v)) .
shiftOnce = O(xs) => padHigh(xs) .
shiftOnce = I(xs) => padHigh(xs) .
padHigh = EndBits() => O(EndBits()) .
padHigh = O(xs) => O(padHigh(xs)) .
padHigh = I(xs) => I(padHigh(xs)) .

secondValue = BothDone(a,b) => b .
chooseValue = On(y,n) => y .
chooseValue = Off(y,n) => n .
requireValue = On(v) => v .
listLength = EmptyList() => EndCount() .
listLength = LinkList(x,xs) => Successor(listLength(xs)) .
listView = EmptyList() => NoItem() .
listView = LinkList(x,xs) => ItemAndTail(x,xs) .
listFirst = LinkList(x,xs) => x .
listTail = LinkList(x,xs) => xs .
# A focused path already carries the unaffected siblings.
readFocus = Focus(old,fresh) => old .
readFocus = OnLeft(x,r) => readFocus(x) .
readFocus = OnRight(l,x) => readFocus(x) .
writeFocus = Focus(old,fresh) => Leaf(fresh) .
writeFocus = OnLeft(x,r) => Fork(writeFocus(x),r) .
writeFocus = OnRight(l,x) => Fork(l,writeFocus(x)) .

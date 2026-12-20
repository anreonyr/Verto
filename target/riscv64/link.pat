# Persistent compiler state lives in scratch RAM, separate from emitted bytes.
# Scalar cells 0..7 hold PC, pool count, string bytes, native mode, op serial,
# reserved slot, rule list and catalog cursor.
var = Slot(i) => add(shl(n1(),n24()),shl(i,n3())) .
get = Slot(i) => load(var(Slot(i))) .
set = Slot(i,x) => put(var(Slot(i)),x) .
out = Base() => shl(n1(),n25()) .
pool = Base() => add(out(Base()),shl(n1(),n19())) .
directory = Base() => pick(get(Slot(n3())),shl(n1(),n13()),shl(n1(),n11())) .

# Separate 64 KiB hash tables for rules, fixed labels, literals, forms and registers.
# Values in a fresh workspace are zero. A key in memory is always Text.
slot = Key(page,s) => probe(Probe(add(shl(n1(),n24()),shl(page,n16())),s,
    band(add(add(shl(octet(s,n0()),n4()),shl(octet(s,sub(size(s),n1())),n2())),
    add(shl(size(s),n7()),octet(s,shr(size(s),n1())))),sub(shl(n1(),n12()),n1())),n0())) .
probe = Probe(base,s,k,tries) => inspectKey(Entry(base,s,k,tries,add(base,shl(k,n4())))) .
inspectKey = Entry(base,s,k,tries,p) => keyCase(pick(eq(load(p),n0()),
    Fresh(p,s),Occupied(base,s,k,tries,p))) .
keyCase = Fresh(p,s) => seq(put(p,s),add(p,n8())) .
keyCase = Occupied(base,s,k,tries,p) => keyCase(pick(same(load(p),s),Found(p),
    Again(base,s,k,tries))) .
keyCase = Found(p) => add(p,n8()) .
keyCase = Again(base,s,k,tries) => probe(Probe(base,s,band(add(k,n1()),sub(shl(n1(),n12()),n1())),
    ensure(lt(tries,shl(n1(),n12())),add(tries,n1())))) .
# The empty text is an actual parser literal. Give it a separate slot.
key = Key(page,s) => lookupKey(pick(size(s),Nonempty(page,s),EmptyKey(page))) .
lookupKey = Nonempty(page,s) => slot(Key(page,s)) .
lookupKey = EmptyKey(page) => var(Slot(add(n64(),page))) .
define = Def(p,v) => put(p,ensure(eq(load(p),n0()),v)) .
need = Ref(p) => ensure(load(p),load(p)) .
entry = Name(s) => need(Ref(slot(Key(n1(),s)))) .
# Indexed labels occupy distinct ranges. Named labels use the second table.
site = Site(x) => site(pick(eq(typeOf(x),n0()),Indexed(x),NamedSite(x))) .
site = Indexed(i) => add(shl(n18(),n20()),shl(ensure(lt(i,shl(n1(),n17())),i),n3())) .
site = NamedSite(x) => slot(Key(n2(),head(x))) .
mark = Label(x) => define(Def(site(Site(x)),add(get(Slot(n0())),n1()))) .
address = At(x) => sub(need(Ref(site(Site(x)))),n1()) .
# Store (form, instruction) for the second pass. The first pass fixes widths.
record = PC(pc) => add(shl(n20(),n20()),shl(pc,n2())) .
issue = Ins(f,x,pc) => seq(ensure(lt(pc,shl(n1(),n19())),pc),
    seq(put(record(PC(pc)),f),seq(put(add(record(PC(pc)),n8()),x),set(Slot(n0(),add(pc,n4())))))) .

# Every constructor and operation below runs in the compiler itself.
lower = Lower(x) => lowerCase(pick(same(head(x),head(Block())),Group(rest(x)),SingleOp(x))) .
lowerCase = Group(xs) => blocks(split(xs)) .
lowerCase = SingleOp(x) => lowerCase(pick(same(head(x),head(Label())),BindSite(x),Classify(x))) .
lowerCase = BindSite(x) => mark(x) .
lowerCase = Classify(x) => lowerCase(Decide(x,load(slot(Key(n4(),head(x)))))) .
lowerCase = Decide(x,f) => lowerCase(pick(f,Real(x,f),Pseudo(x))) .
lowerCase = Real(x,f) => issue(Ins(f,x,get(Slot(n0())))) .
lowerCase = Pseudo(x) => lower(Lower(select(x))) .
blocks = Nil() => n0() .
blocks = Cons(x,xs) => seq(lower(Lower(x)),blocks(split(xs))) .
generate = Fact(x) => lower(Lower(gen(x))) .

# Intern the first occurrence in instruction order. Slots 0 and 1 encode tags.
literal = LiteralKey(x) => intern(Intern(pick(eq(typeOf(x),n1()),TextValue(x),AtomValue(x)))) .
intern = Intern(v) => intern(rawKey(v)) .
rawKey = TextValue(s) => InternText(s,key(Key(n3(),s))) .
rawKey = AtomValue(x) => rawKey(TextValue(head(x))) .
intern = InternText(s,p) => intern(pick(load(p),Existing(load(p)),NewLiteral(s,p,get(Slot(n1())),get(Slot(n2()))))) .
intern = Existing(offset) => offset .
intern = NewLiteral(s,p,count,pos) => intern(Allocate(s,p,count,pos,shl(add(count,n2()),n3()))) .
intern = Allocate(s,p,count,pos,offset) =>
    seq(ensure(lt(offset,directory(Base())),offset),
    seq(ensure(lt(add(pos,size(s)),shl(n56(),n10())),pos),
    seq(put(add(pool(Base()),offset),bor(shl(n1(),n62()),bor(shl(size(s),n32()),pos))),
    seq(copyText(CopyBytes(s,n0(),add(add(pool(Base()),directory(Base())),pos))),
    seq(set(Slot(n1(),add(count,n1()))),seq(set(Slot(n2(),add(pos,size(s)))),put(p,offset))))))) .
copyText = CopyBytes(s,i,p) => copyText(pick(lt(i,size(s)),TransferByte(s,i,p),Done())) .
copyText = Done() => n0() .
copyText = TransferByte(s,i,p) => seq(byte(add(p,i),octet(s,i)),copyText(CopyBytes(s,add(i,n1()),p))) .

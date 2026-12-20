# Traverse each clause backwards. The final expression produces one value.
# A binding is [] or [its register]. The last field is a unary stack height.
analyze = End() => State(nil(), nil(), nil(), cons(Unit(), nil())) .
analyze = Before(change, state) => update(cat(change, state)) .
update = Use0(tag, a, b, c, stack) => State(cons(B0(), nil()), b, c, pop(split(stack))) .
update = Use1(tag, a, b, c, stack) => State(a, cons(B1(), nil()), c, pop(split(stack))) .
update = Use2(tag, a, b, c, stack) => State(a, b, cons(B2(), nil()), pop(split(stack))) .
update = Save0(tag, a, b, c, stack) => State(nil(), b, c, stack) .
update = Save1(tag, a, b, c, stack) => State(a, nil(), c, stack) .
update = Save2(tag, a, b, c, stack) => State(a, b, nil(), stack) .
update = Arity0(tag, a, b, c, stack) => State(a, b, c, pop(split(stack))) .
update = Arity1(tag, a, b, c, stack) => State(a, b, c, stack) .
update = Arity2(tag, a, b, c, stack) => State(a, b, c, cons(Unit(), stack)) .
update = Arity3(tag, a, b, c, stack) => State(a, b, c, cons(Unit(), cons(Unit(), stack))) .
pop = Cons(x, tail) => tail .

# During Read the expression stack is empty. During unary Invoke its last
# item is the argument, so only the values below it survive the call.
snapshot = State(a, b, c, stack) => cat(Fields(), cat(a, cat(b, cat(c, prefix(split(stack)))))) .
prefix = Nil() => nil() .
prefix = Cons(arg, tail) => below(split(tail)) .
below = Nil() => nil() .
below = Cons(x, tail) => cons(V0(), more(split(tail))) .
more = Nil() => nil() .
more = Cons(x, tail) => cons(V1(), nil()) .

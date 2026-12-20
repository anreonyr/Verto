# The fixture exercises empty and multi-argument applications, tagged constructors,
# parameter lowering, postorder, text patterns, fixed bits, and slices.
a = Foo(x,y) => Call(x,Bar(),Baz(x,y)) .
b = Pair(x,y) => fn(x,nested(x,y)) .
c = name:/[a-z]+/ "," other:Name => Pair(name,other) .
word = Example(n) => [001 n[3:1] n[0]] .
notfn = None() => fnx() .

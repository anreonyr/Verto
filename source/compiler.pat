# A compiler for the Pattern VM. The parser supplies Module, Rule and Expr terms.
compile = Module(rules) => Image(clauses(split(rules))) .
clauses = Nil() => nil() .
clauses = Cons(r, tail) => cons(clause(r), clauses(split(tail))) .
clause = Rule(name, left, right) => Code(name, pattern(left), emit(right)) .

# Input programs. Each instruction advances the cursor and returns a value.
pattern = Seq(parts) => Text(steps(split(parts))) .
pattern = Shape(tag, fields) => Term(tag, members(split(fields))) .
pattern = Layout(fields) => Word(layout(split(fields))) .
steps = Nil() => nil() .
steps = Cons(p, tail) => cons(step(p), steps(split(tail))) .
step = Bind(name, atom) => Save(name, step(atom)) .
step = Use(name) => Read(name) .
step = Lit(text) => Match(text) .
step = Regex(text) => Scan(text) .
step = Many(atom) => Star(step(atom)) .
step = Some(atom) => Plus(step(atom)) .
members = Nil() => nil() .
members = Cons(v, tail) => cons(Save(identifier(v), Item()), members(split(tail))) .
identifier = Var(name) => name .
layout = Nil() => nil() .
layout = Cons(f, tail) => cons(field(f), layout(split(tail))) .
field = Width(name, width) => Save(name, Take(number(width))) .
field = Fixed(bits) => Match(bits) .

# Output programs. Postorder traversal makes the value stack explicit.
emit = Var(name) => cons(Load(name), nil()) .
emit = Bits(text) => cons(Const(text), nil()) .
emit = Slice(name, hi, lo) => cons(Load(name), cons(Cut(number(hi), number(lo)), nil())) .
emit = Pack(items) => cat(expressions(split(items)), cons(Join(size(items)), nil())) .
emit = Call(name, args) => application(cat(kind(name), cons(args, nil()))) .
kind = /fn$/ => Lambda() .
kind = name:/[A-Za-z_][A-Za-z_0-9]*/ => Named(name) .
application = Named(name, args) => cat(expressions(split(args)), cons(Invoke(name, size(args)), nil())) .
application = Lambda(args) => function(cat(Parameters(), args)) .
function = Parameters(param, body) => cons(Close(identifier(param), emit(body)), nil()) .
expressions = Nil() => nil() .
expressions = Cons(e, tail) => cat(emit(e), expressions(split(tail))) .

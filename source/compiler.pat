# Compile input patterns first. Preserve each right-hand tree for output lowering.
compile = Module(rules) => Program(clauses(split(rules))) .
clauses = Nil() => nil() .
clauses = Cons(r, tail) => cons(clause(r), clauses(split(tail))) .
clause = Rule(name, left, right) => Clause(name, pattern(left), right) .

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

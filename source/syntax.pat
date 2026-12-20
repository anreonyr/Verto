# The parser for this file. Gap is explicit and belongs to this grammar.
File = Gap rules:Rule+ => Module(rules) .
Rule = name:Name "=" Gap left:Pattern "=>" Gap right:Expr "." Gap
    => Rule(name, left, right) .

# Source patterns lower to the same sequence of matching operations.
Pattern = "[" Gap fields:Field+ "]" Gap => Layout(fields) .
Field = name:Name ":" Gap width:Index => Width(name, width) .
Field = bits:/[01]+/ Gap => Fixed(bits) .
Pattern = name:Name "(" Gap args:Args ")" Gap => Shape(name, args) .
Pattern = parts:Part+ => Seq(parts) .
Part = key:Name ":" Gap item:Repeat => Bind(key, item) .
Part = item:Repeat => item .
Repeat = atom:Atom "*" Gap => Many(atom) .
Repeat = atom:Atom "+" Gap => Some(atom) .
Repeat = atom:Atom => atom .

Atom = /"/ text:/[^"\r\n]*/ /"/ Gap => Lit(text) .
Atom = "/" body:/[^\x2f\r\n]+/ "/" Gap => Regex(body) .
Atom = name:Name => Use(name) .

# Result expressions. Bit literals retain their leading zeroes.
Expr = "[" Gap fields:Expr+ "]" Gap => Pack(fields) .
Expr = name:Name "(" Gap args:Args ")" Gap => Call(name, args) .
Expr = name:Name "[" Gap hi:Index ":" Gap lo:Index "]" Gap => Slice(name, hi, lo) .
Expr = name:Name "[" Gap bit:Index "]" Gap => Slice(name, bit, bit) .
Expr = name:Name => Var(name) .
Expr = bits:/[01]+/ Gap => Bits(bits) .
Args = first:Expr rest:Next* => cons(first, rest) .
Args = "" => nil() .
Next = "," Gap value:Expr => value .
Index = n:/[0-9]+/ Gap => n .
Name = text:/[A-Za-z_][A-Za-z_0-9]*/ Gap => text .
Gap = text:/(?:[ \t\r\n]|#[^\n]*)*/ => text .

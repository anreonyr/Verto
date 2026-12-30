<h1 align="center"><code>(.*)</code> Verto</h1>

<p align="center">
  A self-hosting programming language built on pattern matching and rewriting.
</p>

<p align="center">
  <a href="#build">Build</a> · <a href="#read">Read the source</a> · <a href="#verify">Verify</a> · <a href="README.zh-CN.md">简体中文</a>
</p>

---

### Ⅰ · Bits

*It begins with a sequence of bits.*

```text
00111101 00111110
```

Keep those two bytes.

### Ⅱ · Pattern

Take the first item off one list. Put it at the front of another.

```verto
[[x : xs], tail] => Turn [xs, [x : tail]]
```

To the left of `=>`, the pattern `[x : xs]` names the first item `x` and the rest `xs`. To the right, `[x : tail]` puts that same item at the front of `tail`.

What happens if we keep going?

### Ⅲ · Recursion

```verto
Turn
    [~, tail] => tail
    [[x : xs], tail] => Turn [xs, [x : tail]]

Reverse xs => Turn [xs, ~]
```

When the first list is empty (`~`), return the second.

```text
Turn ["otreV", ~]
Turn ["treV", "o"]
Turn ["reV", "to"]
Turn ["eV", "rto"]
Turn ["V", "erto"]
Turn [~, "Verto"]
"Verto"
```

That is the entire [implementation of `Reverse`](Sequence/Tree.vt#L35-L39). Try it on the logo. In Verto, [`(.*)`](document/Language.md#L92-L97) is a list of two bits, `[., *]`. `Reverse (.*)` gives `(*.)`.

Now look at the [compiler’s lexer](Compiler/Syntax/Token.vt#L154-L157). It collects tokens by putting each new one at the front of a list. When it reaches a line feed, it has a whole line backwards.

```verto
[[10 : _], word, acc, _] => Reverse Flush [word, acc]
```

There’s `Reverse` again.

### Ⅳ · Verto

The lexer is written in Verto.

So when Verto compiles itself, the lexer reads the line you just read. It collects the tokens in reverse order, reaches the end of the line, and calls `Reverse` on a list containing the word `Reverse`.

### Ⅲ · Recursion

Give the [seed compiler](tool/seed.elf) the [source of Verto](Compiler/Project.vt). Give the resulting compiler that same source. Do it once more.

```sh
make selfhost
```

[Three generations, identical byte for byte.](https://github.com/anreonyr/Verto/actions/runs/52780492383)

Each generation has to read the rules that tell it how to read rules.

### Ⅱ · Pattern

What does a machine instruction look like in Verto?

```verto
Addi [Second, First, 1]
```

Take the value in `First`, add one, and put the result in `Second`.

The [RISC-V encoder](Compiler/Target/ISA/RV64I/Encode.vt#L68) reads this instruction the way `Turn` reads a list. It matches a pattern and rearranges the pieces.

```verto
[[?Addi, d, a, k], fields]
    => IFormat [d, a, Displacement [k, fields], (...), (..*..**), fields]

IFormat [d, a, b12, kind, opcode, fields]
    => LittleEndian [[b12, Register [a, fields], kind, Register [d, fields], opcode]]
```

Follow the `1`. It comes **last** in `Addi`. Its twelve bits come **first** in the word passed to [`LittleEndian`](Compiler/Target/ISA/RV64I/Fields.vt#L5-L10).

| `b12` | [`First`](Compiler/Target/ABI/Registers.vt#L7) | `kind` | [`Second`](Compiler/Target/ABI/Registers.vt#L7) | `opcode` |
| --- | --- | --- | --- | --- |
| `...........*` | `..*.*` | `...` | `..**.` | `..*..**` |
| `000000000001` | `00101` | `000` | `00110` | `0010011` |

Start with `61` in `First`. After the instruction, `First` still holds `61` and `Second` holds `62`.

Back in the [lexer](Compiler/Syntax/Token.vt#L145-L146), those two numbers appear side by side.

```verto
Lex
    [[61, 62 : rest], word, acc, _] => Lex [rest, ~, [ForwardArrow : Flush [word, acc]], FirstKind rest]
```

In ASCII, 61 is `=` and 62 is `>`.

**The rule that recognizes `=>` contains the very arrow it recognizes.**

### Ⅰ · Bits

```text
00111101 00111110
```

```verto
=>
```

*It begins with a sequence of bits.*

---

## Build

### Native x86-64

In a trusted checkout with Python 3.9 or later, run `python3 tool/bootstrap.py --verify` on Linux or `python tool/bootstrap.py --verify` on Windows. Each generation requests its own sources starting at [Build.vt](Build.vt). The third compiler builds the Reverse example and the host runs it.

[Native bootstrapping](document/Targets.md) uses the host seed and the Python standard library. It produces `build/LinuxX64/verto` or `build/WindowsX64/Verto.exe` without the RV64I interpreter, GCC or Make.

### RV64I and cross-compilation

Use little-endian 64-bit Linux with GCC, GNU Make, standard GNU utilities and `/proc/self/fd`. The repository includes the seed and an [RV64I interpreter](tool/Guest.c). Once cloned, it builds offline.

```sh
git clone https://github.com/anreonyr/Verto.git
cd Verto
make -j2
printf otreV | build/run build/Reverse.elf
```

Standard output is `Verto`. Execution statistics go to standard error.

The [example](Examples/Reverse/Main.vt) is a single rule, `Run xs => Flip xs`. Its [project](Examples/Reverse/Project.vt) imports `Reverse` from [Sequence](Sequence/Project.vt) as `Flip`. The compiler imports the same rule by its original name.

Try [Position](Examples/Position/Main.vt) next. It requires the first two bytes to match and replaces the first with the third.

```sh
printf AAB | build/run build/Position.elf
```

This prints `BA`. With `ACB`, the match fails and the program exits with status 1 without writing any bytes.

To build [all three compilers](document/Targets.md), run `make -j2 targets` with Python 3 on Linux x86-64. The same seed produces `build/Verto.elf` (RV64I), `build/verto` (Linux x86-64) and `build/Verto.exe` (Windows x86-64). The [build rules](Build.vt) bind the instruction set, calling convention, services and image writer.

## Read

| Start with a question | Follow the source |
| --- | --- |
| How do I write my first rule? | [Language and examples](document/Language.md) |
| How does a project choose its entry point? | [Projects and bootstrapping](document/Project.md) · [Build.vt](Build.vt) |
| How does Verto compile a rule? | [Compiler](Compiler/Main.vt) · [Core](Compiler/Core/Rewrite.vt) · [Target](Compiler/Target/ISA/RV64I/Build.vt) |
| When does a read need the old value? | [Machine state](document/Platform.md) |
| How does unfinished work get shared? | [Runtime](document/Runtime.md) |
| How does an instruction become bits? | [Instruction selection](Compiler/Target/ISA/RV64I/Runtime.vt#L35) · [Encoding](Compiler/Target/ISA/RV64I/Encode.vt#L91-L92) |
| How does Verto read its own source? | [Lexer](Compiler/Syntax/Token.vt) · [Source](Compiler/Syntax/Source.vt) |

`Core` belongs to the compiler, along with name tables, bit encoding and `Cell`. Projects import the operations they need from `Sequence` explicitly. Verto loads no standard library implicitly.

## Verify

Tests also require Python 3 and its standard library.

| Command | What it does |
| --- | --- |
| `make build/Verto.elf` | Build the compiler from the seed |
| `make build/Reverse.elf` | Compile the example with the new compiler |
| `make test` | Examples, language, projects, machine state, layout, heap and services |
| `make heap` | Sharing across collections, growth, slot reuse and exhaustion |
| `make selfhost` | Three fresh builds, comparing both executables and input records |
| `make reproduce` | An independent build in an empty directory, followed by a swap program |
| `make -j2 verify` | All of the above, plus a byte comparison of the third generation against the seed |
| `make clean` | Remove the local `build/` directory |

Normal builds check the tools and inputs read by the last build before reusing its output. After changing the compiler, run `make selfhost` first. If the image changes, review the differences before replacing `tool/seed.elf` with the stable third generation and running `make -j2 verify`.

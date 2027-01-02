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

That is the entire [implementation of `Reverse`](Sequence/Tree.vt#L35-L39). Try it on the logo. In Verto, [`(.*)`](document/Language.md#原子字符和位串) is a list of two bits, `[., *]`. `Reverse (.*)` gives `(*.)`.

Now look at the [compiler’s lexer](Compiler/Syntax/Token.vt#L133). It collects tokens by putting each new one at the front of a list. When it reaches a line feed, it has a whole line backwards.

```verto
[[(.*.*....) : _], word, acc, _] => Reverse Flush [word, acc]
```

The eight bits in `(.*.*....)` match the line feed `'\n'`, least significant bit first. There’s `Reverse` again.

### Ⅳ · Verto

The lexer is written in Verto.

So when Verto compiles itself, the lexer reads the line you just read. It collects the tokens in reverse order, reaches the end of the line, and calls `Reverse` on a list containing the word `Reverse`.

### Ⅲ · Recursion

Give the [Linux](tool/seed-linux-x64) or [Windows](tool/seed-windows-x64.exe) seed compiler the [source of Verto](Compiler/Project.vt). If the result differs from the compiler you ran, give it the same source and repeat.

```sh
./tool/seed-linux-x64 --verify
```

[A compiler that produces itself byte for byte has reached a fixed point.](https://github.com/anreonyr/Verto/actions/workflows/verify.yml)

Each generation has to read the rules that tell it how to read rules.

### Ⅱ · Pattern

What does a machine instruction look like in Verto?

```verto
Addi [Second, First, (*.......)]
```

Take the value in `First`, add one, and put the result in `Second`.

The [RISC-V encoder](Compiler/Target/ISA/RV64I/Encode.vt) reads this instruction the way `Turn` reads a list. It matches a pattern and rearranges the pieces.

```verto
[[?Addi, d, a, k], fields]
    => IFormat [d, a, Displacement [k, fields], (...), (..*..**), fields]

IFormat [d, a, b12, kind, opcode, fields]
    => LittleEndian [[b12, Register [a, fields], kind, Register [d, fields], opcode]]
```

Follow the `(*.......)`. It comes **last** in `Addi`. Its twelve bits come **first** in the word passed to [`LittleEndian`](Compiler/Target/ISA/RV64I/Fields.vt#L5-L10).

| `b12` | [`First`](Compiler/Target/ABI/Registers.vt#L7) | `kind` | [`Second`](Compiler/Target/ABI/Registers.vt#L7) | `opcode` |
| --- | --- | --- | --- | --- |
| `...........*` | `..*.*` | `...` | `..**.` | `..*..**` |
| `000000000001` | `00101` | `000` | `00110` | `0010011` |

Start with `61` in `First`. After the instruction, `First` still holds `61` and `Second` holds `62`.

Back in the [lexer](Compiler/Syntax/Token.vt#L124-L125), their ASCII characters appear side by side.

```verto
Lex
    [['=', '>' : rest], word, acc, _] => Lex [rest, ~, [ForwardArrow : Flush [word, acc]], FirstKind rest]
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

From a trusted checkout, run the native seed directly. Its [Verto driver](Compiler/Driver/Build.vt) uses [ordinary rules](Process/Adapter.vt) to keep each pending application alive across file reads and calls the next compiler in the same process. No shell, Python, Make or external compiler is required. With no arguments, the seed still reads a compiler packet from standard input.

| Purpose | Linux | Windows |
|---|---|---|
| Build once | `./tool/seed-linux-x64 --build` | `.\tool\seed-windows-x64.exe --build` |
| Verify a fixed point | `./tool/seed-linux-x64 --verify` | `.\tool\seed-windows-x64.exe --verify` |
| Reproduce the seed | `./tool/seed-linux-x64 --reproduce` | `.\tool\seed-windows-x64.exe --reproduce` |

[Build and verification](document/Targets.md) write `build/LinuxX64/verto` or `build/WindowsX64/Verto.exe`. Reproduction works in memory and checks the newly built compiler against the seed. All three commands leave the seeds untouched.

### Build a project or cross-compile

Use the same flags with `.\tool\seed-windows-x64.exe` on Windows. The target defaults to the host.

```sh
./tool/seed-linux-x64 --goal Reverse
./tool/seed-linux-x64 --target RV64I --goal Reverse
```

The first command builds `build/LinuxX64/LinuxX64/Reverse` or `build/WindowsX64/WindowsX64/Reverse.exe`. Feed it `otreV` without a trailing newline to get `Verto`. The [example](Examples/Reverse/Main.vt) has one rule, `Run xs => Flip xs`. Its [project](Examples/Reverse/Project.vt) imports `Reverse` from [Sequence](Sequence/Project.vt) under the local name `Flip`.

The second command produces `build/<host>/RV64I/Reverse.elf`. You can also select `LinuxX64` or `WindowsX64`. The [build rules](Build.vt) bind the ISA, ABI, system services and image writer. The cross-compiler runs on the current host.

## Read

| Start with a question | Follow the source |
| --- | --- |
| How do I write my first rule? | [Language and examples](document/Language.md) |
| What can Alpha programs rely on? | [Frozen Alpha specification](document/Specification.md) · [D01–D11 decisions](document/Decisions.md) (in Chinese) |
| How does a project choose its entry point? | [Projects and bootstrapping](document/Project.md) · [Build.vt](Build.vt) |
| How does Verto compile a rule? | [Compiler](Compiler/Main.vt) · [Core](Compiler/Core/Rewrite.vt) · [Target](Compiler/Target/ISA/RV64I/Build.vt) |
| When does a read need the old value? | [Machine state](document/Platform.md) |
| How does unfinished work get shared? | [Runtime](document/Runtime.md) |
| How does an instruction become bits? | [Instruction selection](Compiler/Target/ISA/RV64I/Runtime.vt#L35) · [Encoding](Compiler/Target/ISA/RV64I/Encode.vt) |
| How does Verto read its own source? | [Lexer](Compiler/Syntax/Token.vt) · [Source](Compiler/Syntax/Source.vt) |

`Core` belongs to the compiler, along with name tables, bit encoding and `Cell`. Projects import the operations they need from `Sequence` explicitly. Verto loads no standard library implicitly.

## Verify

With Python 3.9 or later, run `python3 -Bu test/verify.py` on Linux or `python -Bu test/verify.py` on Windows for the [full suite](document/Targets.md#acceptance). Both native hosts verify convergence, reproduce the seed independently, test the language, octets, projects, layout, services, heap and machine state, and compare their compilation results. RV64I output is cross-compiled and inspected statically.

Append `smoke`, `language`, `octets`, `projects`, `definitions`, `layout`, `service`, `heap`, `fixedpoint`, `reproduce` or `matrix` to select a suite. A compiler change can produce a new fixed point that differs from the checked-in seed. Review any image differences and compare hosts before updating a seed.

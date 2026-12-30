<h1 align="center"><code>(.*)</code> Verto</h1>

<p align="center">
  Verto 是一门以模式匹配与替换为基础、能够编译自身的编程语言。
</p>

<p align="center">
  <a href="#构建">构建</a> · <a href="#阅读源码">阅读源码</a> · <a href="#验证">验证</a> · <a href="README.md">English</a>
</p>

---

### Ⅰ · 位串

*一切始于一串比特。*

```text
00111101 00111110
```

先记住这两个字节。

### Ⅱ · 模式

从一个列表的开头取出一项，放到另一个列表的开头。

```verto
[[x : xs], tail] => Turn [xs, [x : tail]]
```

在 `=>` 左边，`[x : xs]` 把首项记作 `x`，把余下的部分记作 `xs`。到了右边，`[x : tail]` 把这个 `x` 放到了 `tail` 前面。

一直这样做下去，会发生什么？

### Ⅲ · 递归

```verto
Turn
    [~, tail] => tail
    [[x : xs], tail] => Turn [xs, [x : tail]]

Reverse xs => Turn [xs, ~]
```

等第一个列表空了（`~`），就返回第二个列表。

```text
Turn ["otreV", ~]
Turn ["treV", "o"]
Turn ["reV", "to"]
Turn ["eV", "rto"]
Turn ["V", "erto"]
Turn [~, "Verto"]
"Verto"
```

这就是 [`Reverse` 的全部实现](Sequence/Tree.vt#L35-L39)。拿页首的标志试试。在 Verto 里，[`(.*)`](document/Language.md#L92-L97) 是由两个比特组成的列表 `[., *]`。`Reverse (.*)` 的结果是 `(*.)`。

再看看[编译器的词法分析器](Compiler/Syntax/Token.vt#L154-L157)。每读到一个词法单元，它就把这个单元放到列表开头。等读到换行符，整行的顺序恰好反了过来。

```verto
[[10 : _], word, acc, _] => Reverse Flush [word, acc]
```

又见到了 `Reverse`。

### Ⅳ · Verto

词法分析器也是用 Verto 写的。

于是，Verto 编译自己时，也会读到你刚读过的那行代码。读到行尾，它会调用 `Reverse`，把这一行的词法单元翻转过来。其中一个词，正是 `Reverse`。

### Ⅲ · 递归

把 [Verto 的源码](Compiler/Project.vt) 交给[种子编译器](tool/seed.elf)。再把同一份源码交给刚编译出来的编译器。然后，再来一次。

```sh
make selfhost
```

[三代编译器，逐字节相同。](https://github.com/anreonyr/Verto/actions/runs/52780492383)

每一代都要读懂那些教它如何读规则的规则。

### Ⅱ · 模式

在 Verto 里，一条机器指令长什么样？

```verto
Addi [Second, First, 1]
```

取出 `First` 中的值，加一，把结果写入 `Second`。

[RISC-V 编码器](Compiler/Target/ISA/RV64I/Encode.vt#L68) 读这条指令，就像 `Turn` 读列表一样。匹配一个模式，再把各部分重新排列。

```verto
[[?Addi, d, a, k], fields]
    => IFormat [d, a, Displacement [k, fields], (...), (..*..**), fields]

IFormat [d, a, b12, kind, opcode, fields]
    => LittleEndian [[b12, Register [a, fields], kind, Register [d, fields], opcode]]
```

留意那个 `1`。它在 `Addi` 里排在**最后**。等到指令字交给 [`LittleEndian`](Compiler/Target/ISA/RV64I/Fields.vt#L5-L10) 时，表示它的十二个比特却排在了**最前面**。

| `b12` | [`First`](Compiler/Target/ABI/Registers.vt#L7) | `kind` | [`Second`](Compiler/Target/ABI/Registers.vt#L7) | `opcode` |
| --- | --- | --- | --- | --- |
| `...........*` | `..*.*` | `...` | `..**.` | `..*..**` |
| `000000000001` | `00101` | `000` | `00110` | `0010011` |

假设 `First` 里存着 `61`。执行这条指令后，`First` 里仍是 `61`，`Second` 里有了 `62`。

回到[词法分析器](Compiler/Syntax/Token.vt#L145-L146)，这两个数恰好并排出现。

```verto
Lex
    [[61, 62 : rest], word, acc, _] => Lex [rest, ~, [ForwardArrow : Flush [word, acc]], FirstKind rest]
```

在 ASCII 中，61 是 `=`，62 是 `>`。

**识别 `=>` 的那条规则里，就写着它要识别的 `=>`。**

### Ⅰ · 位串

```text
00111101 00111110
```

```verto
=>
```

*一切始于一串比特。*

---

## 构建

### 原生 x86-64

在可信的源码树中使用 Python 3.9 或更新版本。Linux 运行 `python3 tool/bootstrap.py --verify`，Windows 运行 `python tool/bootstrap.py --verify`。每代从 [Build.vt](Build.vt) 重新请求源码，三代自举后用第三代编译并运行反转示例。

[原生自举](document/Targets.md)只用本机种子和 Python 标准库。产物为 `build/LinuxX64/verto` 或 `build/WindowsX64/Verto.exe`。无需 RV64I 执行器、GCC 或 Make。

### RV64I 和互编

需要小端 64 位 Linux、GCC、GNU Make、常用 GNU 命令行工具和可用的 `/proc/self/fd`。仓库自带种子编译器和 [RV64I 解释器](tool/Guest.c)，克隆后即可离线构建。

```sh
git clone https://github.com/anreonyr/Verto.git
cd Verto
make -j2
printf otreV | build/run build/Reverse.elf
```

标准输出为 `Verto`，执行统计写入标准错误。

这个[示例](Examples/Reverse/Main.vt) 只有一条规则 `Run xs => Flip xs`。它的[工程描述](Examples/Reverse/Project.vt) 从 [Sequence](Sequence/Project.vt) 导入 `Reverse`，在本地取名为 `Flip`。编译器也导入了这条规则，沿用原名。

再试试 [Position](Examples/Position/Main.vt)。它要求前两个字节相同，再用第三个字节替换第一个位置的内容。

```sh
printf AAB | build/run build/Position.elf
```

输出为 `BA`。把输入换成 `ACB`，匹配就会失败，程序以状态码 1 退出，不输出任何字节。

在 Linux x86-64 上准备好 Python 3，运行 `make -j2 targets` 即可用同一个种子构建[三个编译器](document/Targets.md)。产物分别为 `build/Verto.elf`（RV64I）、`build/verto`（Linux x86-64）和 `build/Verto.exe`（Windows x86-64）。[构建规则](Build.vt)绑定指令集、调用约定、系统服务和镜像格式。

## 阅读源码

| 想了解什么 | 从哪里读起 |
| --- | --- |
| 怎样写出第一条规则？ | [语言与实例](document/Language.md) |
| 工程如何选择入口？ | [工程与自举](document/Project.md) · [Build.vt](Build.vt) |
| Verto 怎样编译一条规则？ | [编译器入口](Compiler/Main.vt) · [核心替换](Compiler/Core/Rewrite.vt) · [目标代码生成](Compiler/Target/ISA/RV64I/Build.vt) |
| 什么时候需要读取旧值？ | [机器状态](document/Platform.md) |
| 尚未完成的替换如何共享？ | [运行时](document/Runtime.md) |
| 指令怎样变成位串？ | [指令选择](Compiler/Target/ISA/RV64I/Runtime.vt#L35) · [编码](Compiler/Target/ISA/RV64I/Encode.vt#L91-L92) |
| Verto 怎样读自己的源码？ | [词法分析](Compiler/Syntax/Token.vt) · [源码解析](Compiler/Syntax/Source.vt) |

`Core`、名称表、位串编码和 `Cell` 都在编译器内部实现。各工程从 `Sequence` 显式导入所需的操作。Verto 不会隐式加载标准库。

## 验证

运行测试还需要 Python 3 及其标准库。

| 命令 | 作用 |
| --- | --- |
| `make build/Verto.elf` | 用种子构建编译器 |
| `make build/Reverse.elf` | 用新编译器构建反转示例 |
| `make test` | 运行示例、语言、工程、机器状态、排布、堆和服务的回归测试 |
| `make heap` | 检查跨回收共享、扩容、槽位复用和堆耗尽时的失败行为 |
| `make selfhost` | 从头构建三代编译器，逐字节比较可执行文件和输入记录 |
| `make reproduce` | 在空目录中独立复现编译器，再编译一个交换程序 |
| `make -j2 verify` | 执行全部验证，另将第三代编译器与仓库中的种子逐字节比较 |
| `make clean` | 删除本地的 `build/` 目录 |

常规构建会先核对上次实际读取的输入和使用的工具，再决定能否复用构建结果。修改编译器后，先运行 `make selfhost` 检查镜像是否稳定。如果镜像有变化，核对差异后，用稳定的第三代编译器更新 `tool/seed.elf`，再运行 `make -j2 verify`。

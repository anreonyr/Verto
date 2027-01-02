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

这就是 [`Reverse` 的全部实现](Sequence/Tree.vt#L35-L39)。拿页首的标志试试。在 Verto 里，[`(.*)`](document/Language.md#原子字符和位串) 是由两个比特组成的列表 `[., *]`。`Reverse (.*)` 的结果是 `(*.)`。

再看看[编译器的词法分析器](Compiler/Syntax/Token.vt#L133)。每读到一个词法单元，它就把这个单元放到列表开头。等读到换行符，整行的顺序恰好反了过来。

```verto
[[(.*.*....) : _], word, acc, _] => Reverse Flush [word, acc]
```

这里的 `(.*.*....)` 是换行符 `'\n'` 的八个位，低位在前。又见到了 `Reverse`。

### Ⅳ · Verto

词法分析器也是用 Verto 写的。

于是，Verto 编译自己时，也会读到你刚读过的那行代码。读到行尾，它会调用 `Reverse`，把这一行的词法单元翻转过来。其中一个词，正是 `Reverse`。

### Ⅲ · 递归

把 [Verto 的源码](Compiler/Project.vt) 交给本机的种子编译器（[Linux](tool/seed-linux-x64) 或 [Windows](tool/seed-windows-x64.exe)）。如果得到的编译器与刚才运行的编译器不同，就把同一份源码交给它。

```sh
./tool/seed-linux-x64 --verify
```

[当编译器逐字节生成自己时，自举就到了不动点。](https://github.com/anreonyr/Verto/actions/workflows/verify.yml)

每一代都要读懂那些教它如何读规则的规则。

### Ⅱ · 模式

在 Verto 里，一条机器指令长什么样？

```verto
Addi [Second, First, (*.......)]
```

取出 `First` 中的值，加一，把结果写入 `Second`。

[RISC-V 编码器](Compiler/Target/ISA/RV64I/Encode.vt) 读这条指令，就像 `Turn` 读列表一样。匹配一个模式，再把各部分重新排列。

```verto
[[?Addi, d, a, k], fields]
    => IFormat [d, a, Displacement [k, fields], (...), (..*..**), fields]

IFormat [d, a, b12, kind, opcode, fields]
    => LittleEndian [[b12, Register [a, fields], kind, Register [d, fields], opcode]]
```

留意那个 `(*.......)`。它在 `Addi` 里排在**最后**。等到指令字交给 [`LittleEndian`](Compiler/Target/ISA/RV64I/Fields.vt#L5-L10) 时，表示它的十二个比特却排在了**最前面**。

| `b12` | [`First`](Compiler/Target/ABI/Registers.vt#L7) | `kind` | [`Second`](Compiler/Target/ABI/Registers.vt#L7) | `opcode` |
| --- | --- | --- | --- | --- |
| `...........*` | `..*.*` | `...` | `..**.` | `..*..**` |
| `000000000001` | `00101` | `000` | `00110` | `0010011` |

假设 `First` 里存着 `61`。执行这条指令后，`First` 里仍是 `61`，`Second` 里有了 `62`。

回到[词法分析器](Compiler/Syntax/Token.vt#L124-L125)，这两个值对应的 ASCII 字符恰好并排出现。

```verto
Lex
    [['=', '>' : rest], word, acc, _] => Lex [rest, ~, [ForwardArrow : Flush [word, acc]], FirstKind rest]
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

在可信的仓库根目录直接运行本机种子。[Verto 构建规则](Compiler/Driver/Build.vt) 通过[普通工程规则](Process/Adapter.vt)在读取文件期间保留尚未完成的替换，并在同一进程内调用下一代编译器。构建无需 Shell、Python、Make 或外部编译器。无参数时，种子仍从标准输入接收编译请求。

| 用途 | Linux | Windows |
|---|---|---|
| 日常构建一次 | `./tool/seed-linux-x64 --build` | `.\tool\seed-windows-x64.exe --build` |
| 自举至不动点 | `./tool/seed-linux-x64 --verify` | `.\tool\seed-windows-x64.exe --verify` |
| 独立复现种子 | `./tool/seed-linux-x64 --reproduce` | `.\tool\seed-windows-x64.exe --reproduce` |

[构建和自举](document/Targets.md)写入 `build/LinuxX64/verto` 或 `build/WindowsX64/Verto.exe`。种子复现在内存中重建编译器并核对种子。三个命令都不会改写种子。

### 构建工程与互编

Windows 使用 `.\tool\seed-windows-x64.exe` 和相同的选项。省略目标时生成本机程序。

```sh
./tool/seed-linux-x64 --goal Reverse
./tool/seed-linux-x64 --target RV64I --goal Reverse
```

第一条命令生成 `build/LinuxX64/LinuxX64/Reverse` 或 `build/WindowsX64/WindowsX64/Reverse.exe`。输入 `otreV`，末尾不加换行，得到 `Verto`。这个[示例](Examples/Reverse/Main.vt) 只有一条规则 `Run xs => Flip xs`。它的[工程描述](Examples/Reverse/Project.vt) 从 [Sequence](Sequence/Project.vt) 导入 `Reverse`，在本地取名为 `Flip`。

第二条命令生成 `build/<宿主>/RV64I/Reverse.elf`。也可以选 `LinuxX64` 或 `WindowsX64`。[构建规则](Build.vt) 通过工程绑定选择指令集、调用约定、系统服务和镜像格式。交叉编译器始终在当前宿主上运行。

## 阅读源码

| 想了解什么 | 从哪里读起 |
| --- | --- |
| 怎样写出第一条规则？ | [语言与实例](document/Language.md) |
| Alpha 程序可以依赖哪些行为？ | [Alpha 语言规范（已冻结）](document/Specification.md) · [D01–D11 裁定依据](document/Decisions.md) |
| 工程如何选择入口？ | [工程与自举](document/Project.md) · [Build.vt](Build.vt) |
| Verto 怎样编译一条规则？ | [编译器入口](Compiler/Main.vt) · [核心替换](Compiler/Core/Rewrite.vt) · [目标代码生成](Compiler/Target/ISA/RV64I/Build.vt) |
| 什么时候需要读取旧值？ | [机器状态](document/Platform.md) |
| 尚未完成的替换如何共享？ | [运行时](document/Runtime.md) |
| 指令怎样变成位串？ | [指令选择](Compiler/Target/ISA/RV64I/Runtime.vt#L35) · [编码](Compiler/Target/ISA/RV64I/Encode.vt) |
| Verto 怎样读自己的源码？ | [词法分析](Compiler/Syntax/Token.vt) · [源码解析](Compiler/Syntax/Source.vt) |

`Core`、名称表、位串编码和 `Cell` 都在编译器内部实现。各工程从 `Sequence` 显式导入所需的操作。Verto 不会隐式加载标准库。

## 验证

完整回归测试另需 Python 3.9 或更新版本。在 Linux 上运行 `python3 -Bu test/verify.py`，在 Windows 上运行 `python -Bu test/verify.py` 做[完整验证](document/Targets.md#acceptance)。两台原生宿主分别完成不动点验证、种子复现、语言、字节、工程、布局、服务、堆与机器状态回归，并互相核对编译结果。RV64I 仅做交叉输出和静态检查。

可在命令后加 `smoke`、`language`、`octets`、`projects`、`definitions`、`layout`、`service`、`heap`、`fixedpoint`、`reproduce` 或 `matrix` 单独验证。修改编译器后，新的不动点可能与旧种子不同。更新种子前请核对差异与跨宿主结果。

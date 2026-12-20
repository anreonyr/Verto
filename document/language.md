# Verto 的规则如何工作

一条规则由名称、输入模式与结果表达式组成。左侧匹配时绑定局部名称，右侧使用这些绑定构造结果。名称相同的候选按源码顺序尝试。

```text
swap = Pair(a, b) => Pair(b, a) .
```

输入 `Pair(Left(), Right())` 绑定 `a = Left()` 与 `b = Right()`，输出 `Pair(Right(), Left())`。这个例子只说明重排字段，规则本身没有向原来的存储位置写入。

## 编译器如何读取自身

[syntax.pat](../source/syntax.pat) 的 File 规则跳过空白，要求至少一条 Rule，并把结果构造成 Module。

```text
File = Gap rules:Rule+ => Module(rules) .
```

[compiler.pat](../source/compiler.pat) 接着匹配 Module。这里的 `split` 将序列分成 Nil 或 Cons，两条 clauses 规则分别处理空序列和非空序列。

```text
compile = Module(rules) => Program(clauses(split(rules))) .
clauses = Nil() => nil() .
clauses = Cons(r, tail) => cons(clause(r), clauses(split(tail))) .
clause = Rule(name, left, right) => Clause(name, pattern(left), right) .
```

[build.pat](../source/build.pat) 把 Program 交给 [output.pat](../source/output.pat) 展开右侧表达式，再以 Image 进入指令选择。序列连接可以查看 [V2 推导](sequence.md)。

同一个规则系统因此既能消费 ASCII 文本，也能消费结构化的 Term。一个 Code 保存规则名称、匹配步骤和结果求值步骤。调用方通过名称找到候选规则，构造器通过标签和字段数区分结构。

## 从字段到机器字

[isa.pat](../target/riscv64/isa.pat) 给 Add 指令声明了字段排列。

```text
word = Add(d, a, b) => [0000000 b[4:0] a[4:0] 000 d[4:0] 0110011] .
```

左侧拿到目标寄存器和两个源寄存器。右侧从高到低放入固定字段和三个五位切片。编码器用这份声明计算固定值、操作数掩码和位移。

在当前实现中，Cell 用 8 字节承载一个值或描述符。Site 标识某个空间里的位置，解释它还需要知道空间和布局。例如代码标签在第一遍绑定输出位置，第二遍才根据使用点计算相对偏移。见 [布局与重定位](bootstrap.md)。

## 当前边界

当前 V2 沿用实验 12 的自举子集，已移除内建 cat。前端能表示的语法范围大于后端已能生成机器码的范围。自举源文件依赖 Makefile 指定的顺序、已登记的扫描器、固定的入口以及有限的工作区。大写构造器和小写调用的约定适用于结果表达式，扫描与编码声明有各自的处理规则。

编译器把调用约定写在目标规则中。前端保存跨调用仍然需要的字段，后端为较长表达式使用显式内存帧。读代码时可以对照 [活跃性分析](../source/live.pat)、[前端控制流](../target/riscv64/control.pat) 和 [后端调用约定](../target/riscv64/native.pat)。

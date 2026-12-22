# Verto · Form 同一性与 RV64I 自举

`core/`、`layout/`、`library/`、`addi/`、`choice/` 和它们的示例都使用同一套分项、连接、命名和调用写法。源文件直接交给目标入口。构建使用一份种子 `seed/core.elf`。

## 自举

```sh
make selfhost
```

[Makefile](Makefile) 按固定顺序拼接 Core 源码。`seed/core.elf` 编译这份源码得出第一代，随后每代重编同一份源码。`cmp` 核对种子和三代 ELF 的全部字节。种子是启动输入，`make clean` 会保留它。[执行器](core/run.c) 负责运行 RV64I 指令和处理输入输出。自举本身不需要 Python、LLVM 或外部汇编器。

## 直接运行

以下命令在仓库根目录执行。需要小端 64 位 Linux、GNU Make 和 C11 编译器。运行器预留 8 GiB 虚拟地址空间。首次运行时由种子编译工具和示例。

~~~sh
make all
(printf '\n'; cat core/tests/Splice.vt) | ./run core/core.elf > /tmp/verto-splice.elf
printf 'abcd' | ./run /tmp/verto-splice.elf
./run layout/map.elf <layout/examples/NineWrite.vt
./run layout/mixed.elf <layout/examples/NineWrite.vt | od -An -tx1
./run addi/compiler.elf <addi/examples/Plus.vt | od -An -tx1
./run choice/search.elf <choice/examples/Alternate.vt | od -An -tx1
~~~

第一段程序输出 `cdab`。Core 独立输入的第一行列出外部名称，无外部名称时留空行。布局和指令选择入口直接接受示例文件。运行器将统计信息写到标准错误，标准输出只含程序的结果。

## 从小例子看源码

~~~verto
Main ((p) (q) xs) => (xs (p) (q))
Join () ys => ys
Join ((x) xs) ys => ((x) Join(xs,ys))
~~~

`(p)` 和 `(q)` 各消费一项，xs 捕获余串。右边把 xs 放在最前。未知长度的左片段通过普通 Join 规则连接。已封装的定长前缀直接构造对子。没有给出唯一分界的左侧模式 `(x xs)` 会被拒绝。

| 写法 | 含义 |
|---|---|
| `.`、`*` | 两种 Bit。连续书写只省略空格 |
| `()`、`(())` | 空串、只含空串一项的串 |
| `(a,b)`、`(a b)` | 两个分项、在当前层连接两个串 |
| `[a,b]`、`[A B]` | 两个空间成员、拼接两个已声明片段 |
| `F (a,b)`、`F(a,b)` | 一个二项串实参、两个实参 |
| `s :: P` | 匹配 P，同时保留命中的整个 s |
| `s{a => b,b => a}` | 两处都从修改前的 s 读取 |
| `x[9]@3`、`x[9 8]` | 9 位宽、相对父组偏移 3 位，或 9 位宽、要求 8 位对齐 |
| `@p`、`$n`、`#v`、`Layout(c)` | 布局入口中的位置、跨度、共同 Form 和完整布局 |

~~~verto
Set s[16] :: [a, x[9]@3 :: [c[5],d[4]], b] => s{x => (*..**.*.*)}
~~~

x 从偏移 3 开始，跨过一个字节边界。a 的宽度是 3，b 的宽度是 4。c、d 分别覆盖 x 的前五位和后四位。写回后 x 的值为 345，另外七位保持原值。在 `[a[3],5,b[8]]` 中，中间五位是填充。把 5 改成 `_[5]` 则成为匿名有效位。两者的总跨度都是 16，Form 分别有 11 和 16 位。

### 匹配边界与 Form

~~~verto
Form #v => v
Inspect #v a :: #v #v => (v,a)
~~~

两个入口都先按模式划定范围。每个 `#v` 只在自己的范围内取有序叶子，跳过分组和空串。布局的填充不提供叶子。普通原子作为整体保留。没有叶子时读到 `()`，只有一片时读到该原子，多片时读到一层串。只捕获一次时，右侧必须使用 `v`。

将 `(*...)`、`((*.),(..))`、`((*.),.,.)` 传给 `Inspect`，六种排列的 `v` 都是 `(*...)`。第二个结果 `a` 随中间实参保留原有分组和位置。普通模式 `(a,b)` 仍要求恰好两项。

布局入口用显式更新选择写回。以下三行是独立程序。

~~~verto
F s[16] :: [a[8],b[8]] => (b,a)
F s[16] :: [a[8],b[8]] => s{a => b,b => a}
F s[16] :: [a[8],b[8]] => s{s => s}
~~~

第一行返回交换后的有效位，第二行交换内存中的两个字节，第三行返回原基址并跳过全部存储。有限结果按有效宽度零扩展到 a0。连续开放尾部返回字节指针和位内偏移。子表达式中的更新只构造值，入口的最终更新才写回。详见[返回约定](layout/content.md)。

### 其他入口

- `"3.33333"` 保留七个 ASCII 字节。布局程序写 `f32 "3.33333"` 时调用 [Binary32.vt](library/Binary32.vt) 的普通规则，编译期求出 32 个 Bit。
- Addi 的两个入口接受寄存器状态替换或直接指令。表征搜索器的实验域仍限定为 x5、x6 上的平移。它从选择规则提取 ADD、SUB，验证逆变换并比较指令数。

## 完整重建与验证

~~~sh
make clean
make -j2 verify
~~~

`make clean` 删除运行器、派生源码、生成的机器码和编译器，保留种子、手写规则及独立对照数据。仅重建编译器和示例可用 `make all`，仅核对自举可用 `make selfhost`。完整验证另外需要 Python 3、可加载的 `libLLVM-19.so` 与 Python 包 `unicorn`，本次使用 2.1.4。请保持 Python 断言启用。内存紧张时使用串行构建。

| 目标 | 验证内容 |
|---|---|
| `make selfhost` | 用种子编译 Core，再用每代结果编译同一份源文件，比较种子和三代 ELF |
| `make smoke` | 直接运行几个入口，比较 64 份回归机器码摘要，其中 63 份沿用原值 |
| `make test-native` | 检查全部源码、生成的导出规则和操作目录，交叉验证两个读取器 |
| `make test-core` | 对照解释器和 RV64I，检验匹配边界、投影、空串、递归与并行替换 |
| `make test-layout` | 执行布局、投影、对齐、填充、共同内容和参数换序回归 |
| `make test-addi` | 两种输入路径对照 LLVM，另做逐条执行 |
| `make test-choice` | 穷举 256 对 ADD 与 SUB，再对照独立最短路、LLVM 汇编和寄存器结果，再分别移除 ADD 和 SUB 重测 |
| `make replay` | 用第三代重建库导出器、Addi、选择规则提取器、四个搜索与审计入口、位置示例和两个布局工具，复验全部布局样例 |

### 读取器与生成步骤

[Core 词法规则](core/00.vt) 直接识别双引号、Bit、逗号、紧贴调用和双冒号。[分组](core/01.vt)、[模式与结果](core/02.vt)和[作用域](core/03.vt)把它们构造成匹配树与替换树。布局入口在 [Mixed.vt](layout/Mixed.vt) 中同时识别布局与内容。具名布局引用、对齐与填充由 [Bounds.vt](layout/Bounds.vt) 和 [Placement.vt](layout/Placement.vt) 处理。

构建中会生成两份同语法源码。`layout/generated/Binary32.vt` 在原样复制的函数体之前增加一个导出规则。`choice/Catalog.vt` 由提取器直接读取 `core/native/ISA.vt` 和 `choice/Sub.vt` 后生成。普通输入不经过这两步。C 文件只装载和执行 RV64I 程序。Python 只参与验证。

## 继续阅读

- [TODO 与验收条件](TODO.md)
- [Core 语法与示例](core/verto-core-syntax.md)
- [布局推导](layout/placement.md)与[投影规则](layout/projection.md)
- [同一性](layout/identity.md)与[共同内容及原始位置](layout/content.md)
- [表征搜索的范围和证明](choice/README.md)
- [迁移和验证记录](proof/verification.md)

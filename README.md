# Verto

Verto 用模式描述输入，用替换规则构造结果。编译器把这些规则编译为 RV64I Linux ELF。工程也由 Verto 规则描述，编译器、解释器和示例共用同一套模块装配。

## 先运行一个程序

需要小端 64 位 Linux、GNU Make 和 C11 编译器。运行器预留 8 GiB 虚拟地址空间。以下命令从仓库根目录执行。

~~~sh
make build/reverse.elf
printf abcd | build/run build/reverse.elf
~~~

标准输出是 `dcba`，统计信息写到标准错误。[程序入口](example/reverse/Main.vt)只有一行。

~~~verto
Run xs => Reverse xs
~~~

[工程文件](example/reverse/Project.vt)选择 `Example` 的 `Run`，并把串库的 `Rev` 绑定为 `Reverse`。从这个例子开始可以读懂[模块、名称和组合](document/project.md)。

## 仓库导航

| 任务 | 从这里开始 |
|---|---|
| 阅读或编写规则 | [Core 语法](core/verto-core-syntax.md) 和 [Core 用例](core/tests) |
| 复用规则 | [库声明](program/Library.vt)、[串操作](library/Sequence.vt)、[名称表](library/Table.vt) |
| 修改工程装配 | [输入记录](library/project/Packet.vt)、[求值](library/project/Describe.vt)、[名称解析](library/project/Compose.vt) |
| 阅读编译器 | [工程](program/compile/Project.vt)、[入口](program/compile/Main.vt)、[规则降级](library/Tree.vt)、[机器描述](library/rv64i)、[链接](library/LinkImage.vt) |
| 阅读解释器 | [工程](program/interpret/Project.vt)、[求值规则](library/Evaluate.vt) |
| 调试布局与选择 | [Layout 的装配](program/layout/Project.vt)、[Addi](program/addi/Project.vt)、[Choice](program/choice/Project.vt) |
| 复核自举 | [种子与验证记录](proof/modules.md)、[构建入口](Makefile)、[执行器](tool/run.c) |

## 自举

~~~sh
make selfhost
~~~

`seed/core.elf` 编译包含工程声明与具名源码的 `build/core.src`。随后每一代都编译同一份输入，`cmp` 核对种子和三代 ELF 的全部字节。自举无需 Python、LLVM 或外部汇编器。生成的源码、执行器、编译器和机器码都在 `build/` 中。

## 直接运行

~~~sh
make all
(printf '\n'; cat core/tests/Splice.vt) | build/run build/core.elf > /tmp/verto-splice.elf
printf 'abcd' | build/run /tmp/verto-splice.elf
build/run build/map.elf <layout/examples/NineWrite.vt
build/run build/mixed.elf <layout/examples/NineWrite.vt | od -An -tx1
build/run build/addi.elf <addi/examples/Plus.vt | od -An -tx1
build/run build/search.elf <choice/examples/Alternate.vt | od -An -tx1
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

`make clean` 删除运行器、派生源码、生成的机器码和编译器，保留种子、手写规则及独立对照数据。仅重建编译器和示例可用 `make all`，仅核对自举可用 `make selfhost`。完整验证另外需要 Python 3、可加载的 `libLLVM-19.so` 与 Python 包 `unicorn`，本次使用 2.1.4。请保持 Python 断言启用。布局工具的每个编译进程需要约 3.4 GiB 堆，内存紧张时用 `make verify` 串行执行。

| 目标 | 验证内容 |
|---|---|
| `make selfhost` | 用种子编译 Core，再用每代结果编译同一份工程包，比较种子和三代 ELF |
| `make smoke` | 直接运行几个入口，比较 64 份回归机器码摘要 |
| `make test-project` | 检查计算出的工程描述、导入与再导出、互递归、身份隔离、入口和文件边界 |
| `make test-native` | 检查全部源码、生成的导出规则和操作目录，交叉验证两个读取器 |
| `make test-core` | 对照解释器和 RV64I，检验匹配边界、投影、空串、递归与并行替换 |
| `make test-layout` | 执行布局、投影、对齐、填充、共同内容和参数换序回归 |
| `make test-addi` | 两种输入路径对照 LLVM，另做逐条执行 |
| `make test-choice` | 穷举 256 对 ADD 与 SUB，再对照独立最短路、LLVM 汇编和寄存器结果，再分别移除 ADD 和 SUB 重测 |
| `make replay` | 用第三代重建解释器、反转示例、库导出器、Addi、选择规则提取器、四个搜索与审计入口、位置示例和两个布局工具，复验全部布局样例 |

### 读取器与生成步骤

[Core 词法规则](library/reader/Lex.vt) 直接识别双引号、Bit、逗号、紧贴调用和双冒号。[分组](library/reader/Group.vt)、[模式与结果](library/reader/Pattern.vt)和[作用域](library/reader/Scope.vt)把它们构造成匹配树与替换树。布局入口在 [Mixed.vt](layout/Mixed.vt) 中同时识别布局与内容。具名布局引用、对齐与填充由 [Bounds.vt](layout/Bounds.vt) 和 [Placement.vt](layout/Placement.vt) 处理。

两项源码生成也由 Verto 程序完成。`build/Binary32.vt` 在原样复制的函数体之前增加一个导出规则。`build/Catalog.vt` 由提取器读取两份选择规则组成的 `build/Selectors.vt` 后生成。普通输入不经过这两步。C 文件只装载和执行 RV64I 程序。Python 只参与验证。

## 继续阅读

- [TODO 与验收条件](TODO.md)
- [Core 语法与示例](core/verto-core-syntax.md)
- [布局推导](layout/placement.md)与[投影规则](layout/projection.md)
- [同一性](layout/identity.md)与[共同内容及原始位置](layout/content.md)
- [表征搜索的范围和证明](choice/README.md)
- [工程自举记录](proof/modules.md)与[Form 迁移记录](proof/verification.md)

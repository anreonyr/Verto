# Verto

> 本分支验证[由外层模式决定观察范围](document/observed.md)。默认写法不变，未读取的子串可以跳过。自编译成本与深层转发的栈开销上升，暂不合并。
>
> 前序实验依次验证[局部替换](document/local-rewrite.md)、[子串与左邻](document/neighbours.md)、[单串规则](document/one-tree.md)、[串首匹配](document/head-tree.md)、[出现位置](document/context.md)和[语法规则](document/grammar.md)。下方示例和旧文档尚未全部迁移。

Verto 用模式描述输入，用替换规则构造结果。编译器把普通规则编译为 RV64I Linux ELF。编译器、库和用户程序都用自己的 `Project.vt` 声明边界。选择目标、发现依赖、绑定实例、生成源码也由 Verto 规则完成。

## 先运行一个程序

需要小端 64 位 Linux、可访问的 `/proc/self/fd`、GNU Make 和 C11 编译器。运行器预留 8 GiB 虚拟地址空间。从仓库根目录执行以下命令。

~~~sh
make build/reverse.elf
printf abcd | build/run build/reverse.elf
~~~

标准输出是 `dcba`。标准错误列出读取请求和运行统计。[Run](source/Reverse/source/Main.vt) 只有一行。

~~~verto
Run xs => Reverse xs
~~~

[工程声明](source/Reverse/Project.vt)把 [Sequence](source/Sequence/Project.vt) 导出的 `Rev` 绑定到本地名 `Reverse`。从 [Build.vt](source/Build.vt) 选择 `reverse` 后，编译器只索取两个工程声明和两个源码片段。在相同的根目录里选择 `core` 就能重建编译器。

从[三个字节的交换](document/reading.md)看子串边界、长度如何包含自身，以及怎样从改名后的调用找到声明。[七个问题的对照](document/reading.md#七个问题如何互相约束)列出每项保留的依据与反例。

## 仓库导航

| 目录 | 从哪里读起 |
|---|---|
| [source](source) | [目标](source/Build.vt)、[发现](source/Assembly/source/Visit.vt)、[供给与生成](source/Assembly/source/Supply.vt)、[名称解析](source/Assembly/source/Compose.vt) |
| [tool](tool) | 可自举的种子、[RV64I 运行器](tool/run.c)、[输入输出适配](tool/supply.c) |
| [test](test) | [跨工程验证](test/test_form.py)、[递归发现](test/run.py)、[校验记录](test/proof) |
| [document](document) | [语法](document/syntax.md)、[如何组织工程](document/project.md)、[自举与验证](document/modules.md)、[这次推导为什么停在这里](document/stopping.md)、[后续工作](document/TODO.md) |

## 工程可以包含工程

每一级在 `source/名称/Project.vt` 声明自己的边界。例如 [Compiler](source/Compiler/Project.vt) 导入 `./Machine`，它的子工程 [Image](source/Compiler/source/Image/Project.vt) 导入同层的 `Machine`。两条边指向同一个 [Compiler/Machine](source/Compiler/source/Machine/Project.vt) 实例。外部共享库可写成 `/Sequence`。详见[路径、绑定和作用域](document/project.md)。

[Build.vt](source/Build.vt) 中的 `link` 直接以 `Layout/Export` 为根。运行 `make test SCOPE=Layout/Export` 会选择同一物理工程的测试。编译器和 Python 都不会自动搜索其他层的同名项目。

## 构建

~~~sh
make build/core.elf
make build/mixed.elf
build/run build/mixed.elf < source/Layout/test/examples/ReadNine.vt | od -An -t x1
make selfhost
~~~

单独构建用种子直接处理目标。每次请求都会复核上次读取的文件和产物。输入有变化时重新求值，成功后得到 `build/目标.elf` 和本次完整输入 `build/目标.src`。添加目标只改 Verto 工程。构建自己的源码树时也可以直接执行下列命令，把 `source` 换成自己的路径。

~~~sh
make build/run build/supply
build/supply tool/seed.elf source reverse build/example.src >build/example.elf
~~~

单文件仍可直接编译。第一行给出外部名称，下面的例子留空。

~~~sh
printf '\nMain xs => xs\n' | build/run tool/seed.elf >build/echo.elf
printf abcd | build/run build/echo.elf
~~~

## 从小例子看源码

~~~verto
Main (p, q : xs) => Join xs (p,q)
Join () ys => ys
Join (x : xs) ys => (x : Join(xs,ys))
~~~

`p` 和 `q` 各消费一项，冒号后的 xs 捕获余串。右边把 xs 放在最前。这里显式调用普通规则 `Join`。把右边改成 `(xs (p,q))` 会被拒绝，即使已经定义了 Join。已封装的定长前缀直接构造对子。没有给出唯一分界的左侧模式 `(x xs)` 会被拒绝。

| 写法 | 含义 |
|---|---|
| `.`、`*` | 两种 Bit。连续书写只省略空格 |
| `()`、`(())` | 空串、只含空串一项的串 |
| `(a,b)`、`Join a b` | 构造二项串、显式调用连接规则 |
| `(a : b)`、`(a,b : rest)` | 直接给出右子树，或取前两项后保留尾部 |
| `!Free`、`?Free` | 声明一个身份、匹配这个身份 |
| `[a,b]`、`[A B]` | 两个空间成员、拼接两个已声明片段 |
| `F((a,b))`、`F(a,b)` | 一个二项串实参、两个实参。前者也可写作 `F (a,b)` |
| `s :: P` | 匹配 P，同时保留命中的整个 s |
| `s{a => b,b => a}` | 两处都从修改前的 s 读取 |
| `x[9]@3`、`x[9 8]` | 9 位宽、相对父组偏移 3 位，或 9 位宽、要求 8 位对齐 |
| `@p`、`$c`、`#v` | Site（位置）、Cell（完整布局）、Form（有效内容）。Core 的空间信息由[显式三项串](document/syntax.md#core-中显式提供空间)提供 |
| `$(n, _, _)`、`$(_, a, _)` | 分别取 Cell 中包含填充的总跨度和声明要求的对齐。详见[投影与迁移](document/syntax.md#匹配投影结果) |

~~~verto
Set s[16] :: [a, x[9]@3 :: [c[5],d[4]], b] => s{x => (*..**.*.*)}
~~~

x 从偏移 3 开始，跨过一个字节边界。a 的宽度是 3，b 的宽度是 4。c、d 分别覆盖 x 的前五位和后四位。写回后 x 的值为 345，另外七位保持原值。在 `[a[3],5,b[8]]` 中，中间五位是填充。把 5 改成 `_[5]` 则成为匿名有效位。两者的总跨度都是 16，Form 分别有 11 和 16 位。

### 划分与来源

~~~verto
Read s[16] :: [lo[3], 5, hi[8]] => (lo, hi)
~~~

把十六个输入位从低到高依次命名为 a 到 p。起点和宽度确定后，[编译器](source/Layout/source/Selector.vt)生成一条普通规则。把内部变量改成这些名字，就能直接看出每个结果来自哪里。

~~~verto
Cut a b c d e f g h i j k l m n o p => ((a,b,c),(i,j,k,l,m,n,o,p))
~~~

这条规则与手写规则使用相同的[匹配](source/Evaluator/source/Match.vt)和[代入](source/Evaluator/source/Apply.vt)过程。填充 d 到 h 仍在 s 中。重划 s 时能再次选择它们，重划 `Form(s)` 时只有十一位可用。要知道 hi 从哪里开始，可把入口右侧改为 `Offset hi` 并添加规则 `Offset @(_, n) => i32 n`，结果为 8。详见[从声明到替换](source/Layout/document/projection.md#从声明到替换)。

### 匹配边界与 Form

~~~verto
Form #v => v
Inspect #v a :: #v #v => (v,a)
~~~

两个入口都先按模式划定范围。每个 `#v` 只在自己的范围内取有序叶子，跳过分组和空串。布局的填充不提供叶子。普通原子作为整体保留。没有叶子时读到 `()`，只有一片时读到该原子，多片时读到一层串。只捕获一次时，右侧必须使用 `v`。

将 `(*...)`、`((*.),(..))`、`((*.),.,.)` 传给 `Inspect`，六种排列的 `v` 都是 `(*...)`。第二个结果 `a` 随中间实参保留原有分组和位置。普通模式 `(a,b)` 要求原串恰好两项。`#(a,b)` 则要求取出的 Form 恰好两项。

布局入口用显式更新选择写回。以下三行是独立程序。

~~~verto
F s[16] :: [a[8],b[8]] => (b,a)
F s[16] :: [a[8],b[8]] => s{a => b,b => a}
F s[16] :: [a[8],b[8]] => s{s => s}
~~~

第一行返回交换后的有效位，第二行交换内存中的两个字节，第三行返回原基址并跳过全部存储。有限结果按有效宽度零扩展到 a0。连续开放尾部返回字节指针和位内偏移。子表达式中的更新只构造值，入口的最终更新才写回。重复读取同一位是合法的。同组显式写回目标即使名字不同，也不能覆盖同一位。详见[返回约定](source/Layout/document/content.md)。

### 其他入口

- `"3.33333"` 保留七个 ASCII 字节。布局程序写 `f32 "3.33333"` 时调用 [Binary32.vt](source/Layout/source/Binary32.vt) 的普通规则，编译期求出 32 个 Bit。
- Addi 的两个入口接受寄存器状态替换或直接指令。表征搜索器接受 x5、x6 上的平移和交换。它从选择规则提取 ADD、SUB，验证逆变换并比较指令数。

## 局部测试

每个工程的 `Project.vt` 描述 `source/`。Python 测试和样例随工程放入 `test/`。例如 [Addi](source/Addi) 的测试只构建 `addi`，使用 LLVM 19 对照编码，并用 Unicorn 检查执行结果。同一批检查共享已完成的目标。跨批次复用之前会重新读取依赖。

~~~sh
python3 -B test/run.py --list
make test-addi
make affected BUILD_JOBS=2 TEST_JOBS=2
make test SCOPE=source/Assembly
make test SCOPE=source/Layout/test/test_identity.py
make test
~~~

`make test` 递归运行仓库和工程的测试，`make verify` 另外验证自举、第三代重建和历史摘要。详见[测试归属与依赖](document/testing.md)。

## 完整重建与验证

`make all` 用重建后的编译器执行 [all](source/Build.vt) 列出的目标。默认的 `make` 运行 Python 冒烟测试。测试需要 Python 3.9 或更新版本。全量验证还需要 Unicorn 2.1.4 和可加载的 `libLLVM-19.so`。

~~~sh
make clean
make -j2 verify
for manifest in test/proof/*.sha256; do sha256sum --quiet -c "$manifest"; done
~~~

在有足够内存的机器上，可用 `make -j2 verify BUILD_JOBS=2 TEST_JOBS=2` 并行验证。并行时要为两个 Layout 目标和测试进程同时预留内存。日常开发可用 `make affected` 查找受输入变化影响的检查。[构建与测试复用](document/testing.md#跨次复用)说明了冷验证与 PR 检查的区别。

[自举说明](document/modules.md)记录了如何从旧种子复核来源。三代比较覆盖编译器和输入记录。第三代会重新请求文件、执行生成器、编译公开目标并核对机器码。另见[共同 Form 的验证记录](document/verification.md)、[表征选择](source/Choice/README.md)与[投影](source/Layout/document/projection.md)。

# Verto

Verto 用模式描述一串输入，用替换规则构造结果。可以直接解释规则，也可以用 Verto 编写的编译器生成 RV64I Linux ELF。

本分支实验由外层模式决定读取哪些子串。规则的顺序仍然有效。实现、性能和已知差异见[按需执行实验](document/experiment/observed.md)。历史样例与全量测试仍在迁移。

## 跑一遍 Reverse

需要小端 64 位 Linux、GNU Make、C11 编译器和可用的 `/proc/self/fd`。运行器预留 8 GiB 虚拟地址空间。以下命令在仓库根目录运行。

~~~sh
make build/reverse.elf
printf abcd | build/run build/reverse.elf
~~~

标准输出为 `dcba`，运行统计走标准错误。要读懂这个程序，只需顺着四个文件走一遍。

| 文件 | 它决定什么 |
|---|---|
| [Build.vt](source/Build.vt) | 目标 `reverse` 使用实例 `Reverse`，从 `Examples/Reverse` 装入，入口为 `Run` |
| [Project.vt](source/Examples/Reverse/Project.vt) | 从 `Sequence` 导入 `Rev`，在本地称为 `Reverse` |
| [Main.vt](source/Examples/Reverse/source/Main.vt) | `Run xs => Reverse xs` |
| [Operations.vt](source/Sequence/source/Operations.vt) | `Rev` 通过 `Turn` 把输入逐项移到结果串首 |

`Examples` 只是物理目录，里面的 [Position](source/Examples/Position) 和 [Reverse](source/Examples/Reverse) 各有自己的声明。移动工程时修改目标的物理绑定。私有声明仍属于原实例。[工程地址、绑定与作用域](document/project.md)说明了子工程和同名工程怎样解析。[工程划分](document/scopes.md)记录了为什么编译器的四组源码可以共用一个工程，而生成器仍需单独构建。

## 从一条规则看两条执行路径

~~~verto
Main () => Pick (1,Fail 0,7)
Pick (0,x,_) => (x)
Pick (1,_,y) => (y)
Fail 1 => 11
~~~

`Pick` 收到一个三项串。第一项决定选择哪条规则。第二条只读取第三项，得到 7。`Fail 0` 没有可用规则，但这次无须读取它。逗号分隔同一串的项，`F (a,b)` 和 `F(a,b)` 传入同一棵树。

~~~sh
make build/interpret.elf build/core.elf
printf 'Main () => (65)\n' | build/run build/interpret.elf
printf '\nMain () => (65)\n' | build/run build/core.elf >build/a.elf
build/run build/a.elf
~~~

解释器打印十进制文本 `65` 和换行，原生程序写出字节 `A`。编译器的单文件输入第一行列出外部名称，这里留空。

| 操作 | 解释执行 | 编译为原生代码 |
|---|---|---|
| 读取 | [Reader](source/Reader/Project.vt) 负责词法、分组、身份和模式 | 复用同一个 Reader |
| 确定上下文 | [Context.vt](source/Evaluator/source/Context.vt) | 装入相同的上下文规则 |
| 选择子句 | [Select](source/Evaluator/source/Select.vt) 依次试配 | [Select](source/Compiler/source/Tree/Select.vt) 为每个串首生成候选链 |
| 匹配 | [Match](source/Evaluator/source/Match.vt) 绑定出现并比较 | [Match](source/Compiler/source/Tree/Match.vt) 生成对路径的观察与判断 |
| 代入 | [Apply](source/Evaluator/source/Apply.vt) 用绑定重建结果 | [Apply](source/Compiler/source/Tree/Apply.vt) 构造结果表达式 |
| 输出 | [Interpreter](source/Interpreter/source/Main.vt) 序列化结果 | [Machine](source/Compiler/source/Machine/Lower.vt) 生成指令，[Image](source/Compiler/source/Image/LinkImage.vt) 链接 ELF |

表中顺序帮助定位代码。实际求值时，消费者的模式决定何时展开每一处结果。

## 其他入口

| 想看什么 | 从哪里读 |
|---|---|
| 工程装配 | [Assembly](source/Assembly/Project.vt) 访问声明、供给片段、解析导出与绑定。[宿主](tool/supply.c) 按请求读取文件 |
| 位、位置与写回 | [Layout](source/Layout/Project.vt) 的有序片段组，[划分和写回](source/Layout/document/projection.md) |
| 指令与表征选择 | [Addi](source/Addi)、[Choice](source/Choice/README.md) |
| 串与公共操作 | [Sequence](source/Sequence)、[Exact](source/Exact)、[Table](source/Table)、[Octets](source/Octets)、[Structure](source/Structure) |
| 语言推导 | [各次实验及其基线](document/experiment/README.md)、[推导停止条件](document/stopping.md)、[后续工作](document/TODO.md) |
| 语法与例题 | [三个字节的交换](document/reading.md)、[语法](document/syntax.md)、[布局与投影](document/examples.md)。部分例题仍保留早期写法 |

## 构建与验证

~~~sh
make test-project
make test-rules
make test SCOPE=Examples/Reverse
make -j2 replay BUILD_JOBS=2
for f in test/proof/*.sha256; do sha256sum --quiet -c "$f" || exit 1; done
~~~

`test-project` 检查装配、工程地址、测试发现和两个示例。`test-rules` 检查语法、邻接、求值器的上下文和按需执行。`replay` 比对三代编译器、独立重建的目标和 Layout 样例。完整的 `make verify` 还会执行所有历史测试，当前仍有失败。测试需要 Python 3.9 或更新版本，全量验证还需 Unicorn 2.1.4 和 LLVM 19。

构建自己的工程树时，可将源码根传给 `build/supply tool/seed.elf source reverse build/example.src >build/example.elf`。依赖记录、缓存策略与更多命令见[自举说明](document/modules.md)和[测试归属](document/testing.md)。

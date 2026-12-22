# 用 Verto 规则组织工程

编译器里有两个都叫 `Header` 的规则。[Reader](../library/reader/Group.vt) 用它把缩进内容归入一组，[Machine](../library/rv64i/Elf.vt) 用它产生 ELF 文件头。过去 Make 把两者拼成一份源码，两个分支共享同一个名字。只要任何一方添加一条宽泛的后备规则，另一方的行为就可能变化。

这给出了判断边界的办法。**允许一起竞争匹配的分支放进同一模块。需要独立演化的定义各自拥有身份。** 一个模块可以由多个文件组成。另一模块要使用某个身份，需要定义者导出、使用者导入。工程把这些模块放在一起，再选一个入口。

## 从一个用户程序开始

[反转程序](../example/reverse/Main.vt)只知道本地名 `Reverse`。

~~~verto
Run xs => Reverse xs
~~~

[工程](../example/reverse/Project.vt)也是一个普通 Core 程序。

~~~verto
Main () => (("Example","Run"),(Sequence(()),Example(())))
Sequence () => ("Sequence",("library/Sequence.vt"),"Yes No Same Deeper Less",(),"Rev")
Example () => ("Example",("example/reverse/Main.vt"),"",(("Sequence","Rev","Reverse")),"Run")
~~~

先求值 `Main ()` 得到工程。随后装配器把 `Example` 中的 `Reverse` 绑定到 `Sequence` 中的 `Rev`，选出 `Example` 的 `Run`。运行得到的可执行文件时，`Run` 才接收实际输入。`Main` 和 `Run` 可以同名，两次求值的环境相互独立。

在仓库根目录执行下面的命令。交换打包命令最后两个参数，生成的 ELF 仍逐字节相同。

~~~sh
make build/reverse.elf
sh tool/pack.sh example/reverse/Project.vt example/reverse/Main.vt library/Sequence.vt >build/example.src
build/run build/core.elf <build/example.src >build/example.elf
cmp build/reverse.elf build/example.elf
printf abcd | build/run build/example.elf
~~~

输出为 `dcba`。自建工程也可以直接传给 `tool/pack.sh`。新增目标时，Make 只需知道哪些输入文件会改变构建结果。

## 工程描述的形状

`Main ()` 的结果为 `((入口模块, 入口名), 模块串)`。每一项模块描述有五个字段。

| 字段 | 反转示例中的值 | 作用 |
|---|---|---|
| 模块名 | `"Example"` | 在本次装配中唯一，限定本模块的声明 |
| 源码片段 | `("example/reverse/Main.vt")` | 按给出的顺序读入，同一作用域，片段之间补一个换行。纯接口可用 `()` |
| 共享原子 | `""` | 以空格分隔的协议词汇。双方显式列出的同形原子可相互匹配 |
| 直接导入 | `(("Sequence","Rev","Reverse"))` | 先写提供者和导出名，再写使用者选取的本地名 |
| 导出 | `"Run"` | 空格分隔的本地名称，可包含已导入的名字 |

`("Sequence","Rev Cat")` 同名导入两个导出，三项形式每次给一个导出改名。名字必须是单个 Core 名称。描述中的文本由八位一组、低位在前的 Bit 表示，只接受 ASCII，名称不能含 NUL。路径按传入的字节精确匹配。

工程可以通过普通的递归、参数和替换来计算。以下程序和[回归测试](../test/project.py)里的直接描述产生相同的 ELF。把 `Value () => 65` 放在 `lib.vt`，把 `Run () => (Get(()))` 放在 `app.vt` 即可运行。

~~~verto
Main () => Describe Join("Ap","p")
Join () ys => ys
Join ((x) xs) ys => ((x) Join(xs,ys))
Describe app => ((app,"Run"),(("Lib",("lib.vt"),"",(),"Value"),(app,("app.vt"),"",(("Lib","Value","Get")),"Run")))
~~~

[公共声明](../program/Library.vt)采用同一种方式。构建时把它和具体工程的规则组成一份 Core 程序。只有入口求值选中的模块描述会进入结果。描述用到的辅助规则只在这次求值中可见。

## 从拼写到身份

[工程装配](../library/project/Compose.vt)分两遍做名称解析。

1. `IndexUnits` 读取每个模块的有序片段。`Collect` 收集本地声明，`DeclareUnit` 同时登记共享原子、待解析的导入和导出名单。此时允许出现尚未读到的提供者。
2. `External` 逐层核对导出，`BindingsOf` 解析导入，`CompileAll` 用得到的名称表处理定义和引用。`LocateEntry` 要求所选的导出最终确实拥有规则头。

例如两个库各有一条名为 `Pick` 的私有规则。两者都可以导出 `Value`，使用方把它们分别绑定为 `A` 和 `B`。交换库的出现顺序仍得到 `AB`，交换这两条绑定才得到 `BA`。同一个模块的多个 `Pick` 分支按声明顺序逐个尝试，先命中者胜出。

| 情形 | 可见性与行为 |
|---|---|
| 模式参数、捕获和内层声明 | 保留原来的词法范围。右侧先查模式局部绑定，再查模块环境 |
| 同一模块中的规则头 | 可前向引用，同名多条分支合成有序候选 |
| 跨模块递归 | 两边各自有定义并显式互相导入时成立。只靠别名绕一圈的导出链会被拒绝 |
| 数据 Key | 可单独导出、改名、匹配。没有规则定义的 Key 可以用于构造数据，不能作为程序入口 |
| 共享原子 | 适用于约定同一拼写的协议，如 `Hit` 与 `Absent`。需要所有权隔离的标签应本地声明后导出 |
| 缺失与冲突 | 缺失文件、缺失提供者、私有导入、同层重复绑定、未定义的导出均失败，包括未使用的导入 |
| 展开产生的依赖 | [Fragments](../library/reader/Group.vt) 为未知长度的左片段生成 `Join` 调用，使用者必须声明或导入它 |

再导出保留原始定义。下面的接口可以放在模块串中，用 `("Text","Reverse")` 公开已有的反转规则，不需要文件或转发调用。

~~~verto
Text () => ("Text",(),"",(("Sequence","Rev","Reverse")),"Reverse")
~~~

多条路径指向同一提供者时，工程只列该提供者一次。装配器拒绝同名模块重复登记。当前的组合单位是本次求值得到的模块串，独立构建的两个工程还没有自动合并或版本解析机制。

### 为什么内部键要保留边界

名称表使用平坦键，`#v` 比较 Form 会忽略分组。直接把 `("AB","C")` 和 `("A","BC")` 用作键会丢掉边界。`OwnedKey` 在字节 253 后写入模块名、零字节和本地拼写。两个例子因此能分开。局部声明位置以含 252 和模块名的路径为起点。运行时与后备分支另用 254 和 255。普通引入只改变本地拼写，定义体和原始身份始终只有一份。

## 编译器也是一个工程

下表来自[编译工程](../program/compile/Project.vt)和[公共声明](../program/Library.vt)。依赖列只列直接引入规则的模块。

| 模块 | 直接依赖 | 边界 |
|---|---|---|
| Sequence | 无 | 串操作、长度比较、精确结构比较 |
| Table | 无 | 平坦键查找、唯一插入、从 `Hit` 取值 |
| Octets | Sequence | 位串、字节与小端字段转换 |
| Reader | Sequence、Table | 词法、分组、模式、作用域与规则三元组 |
| Evaluator | Table、Reader | 解释执行。编译器用它计算工程描述 |
| Project | Sequence、Table、Reader、Evaluator、Octets | 读取工程包，绑定导出身份，返回入口和规则串 |
| Tree | Sequence、Table | 规则匹配、分支与替换降级 |
| Machine | Sequence、Octets | RV64I 指令、运行时和 ELF 片段 |
| Image | Sequence、Table、Octets、Machine | 测量、符号、重定位与映像生成 |
| Compiler | Sequence、Reader、Tree、Machine、Octets、Image、Project | 选择输入形式，将解析结果交给后端 |

`BoundValue` 属于 Table，读取器和后端均可独立使用它。编译器依赖求值器的理由可以沿 `Project → DescribeProject → ReadRun` 直接追到。编译和解释共用 `Project` 返回的 `(entry,rules)`。[编译入口](../program/compile/Main.vt)把选定身份送入 `LinkImage`，[解释入口](../program/interpret/Main.vt)把它交给 `Execute`。

## 区分三种顺序

- **文件送达顺序**只影响查找过程。`tool/pack.sh` 依次写一个 NUL、工程程序、若干路径和内容。每个字段用十进制字节数、冒号、原始内容、逗号封装。[Packet](../library/project/Packet.vt)拒绝重复路径、前导零、截断和残余数据。编译器只能读到已经送入的文件。
- **模块排列顺序**决定代码排放和常量首次出现的位置。调整无关模块可以改变 ELF 字节，不能改变名称绑定。可复现构建固定模块顺序。
- **同模块的片段顺序**参与匹配语义。若改变分支顺序，结果可能随之变化。只有刻意共享同一组候选的片段才应这样组合。

## 其他工程怎样组合

[布局工程](../program/layout/Project.vt)让 `Layout finish` 选择 `Report.vt` 或 `Compile.vt` 提供的 `CompletePlan` 和 `LayoutOnly`。生成的 `Binary32.vt` 在 `Quote.vt` 之前，因此专用 `Library` 分支先于后备分支。布局里的 `@p`、`$n`、`Layout(c)`、未定宽度和写回仍由布局自身处理。拆分后的求解、匹配、投影和写回文件仍然共享一个 Layout 作用域。

[选择工程](../program/choice/Project.vt)让四个入口复用同一组规则。`ISA.vt` 和 `Sub.vt` 的有序拼接既给编码器提供 `RV64I` 分支，也作为 [Lift](../choice/Lift.vt) 的输入生成 `Catalog.vt`。读入一段源码作为数据，不会使那段源码的名字进入工具的作用域。

[自举](../proof/modules.md)让上一代编译器运行在这一代的工程包上。上一代只出现在构建依赖里。库、解释器、布局工具与用户程序都通过相同的装配规则编译。

## 当前接口的限制

独立 Core 输入仍可使用首行外部名和后续源码。解释器的独立输入直接使用源码。解释器执行时传入空串，并按行输出结果各数字原子的拼写。原生可执行文件读取标准输入，直接输出字节。工程解析失败时可观察到退出码 1 和空输出，目前没有定位到具体文件和行的诊断。构建依赖仍由 Make 显式列出，工程程序不会扫描目录、下载依赖或打开系统路径。

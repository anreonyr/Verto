# 让提供者给出工程身份

以 Git 树 `1bd62c0` 为基线的独立实验。现有编译器、供给程序、种子和正常构建入口都保持原样。实验在独立目录里重写 17 份工程声明与一份目标脚本。生成的程序用原来的编译器编译。

## 从 Reverse 的第一次请求出发

原先，Build.vt 选择 Examples/Reverse，Reverse 再选择 Library/Sequence。导入 Sequence 的 10 个工程都写入了它所在的分组。搬迁要逐处改动。现在只保留以下三条声明，分别来自三个文件。

~~~verto
reverse () => ("Reverse","Run",())
~~~

~~~verto
Provide () => ("Reverse",())
Main () => (("Main.vt"),"",(("Sequence","Rev","Reverse")),"Run")
~~~

~~~verto
Provide () => ("Sequence",())
Main () => (("Operations.vt"),"Yes No Same Deeper Less",(),"Cat Rev Turn Has Compare")
~~~

提供身份、实例身份和局部名分别参与三个步骤。发布时，Verto 执行提供方声明中的 Provide，得到 Sequence。构建时，装配器按原有的目标与端口绑定选择实例，缺省使用 Sequence。导入时，使用者将 Rev 绑定为 Reverse。两个实例即使使用同一份文件，私有名称仍由各自的实例限定。

## 第一次相遇需要什么

构造两个仓库。一个把唯一提供者放在 Library/Sequence，另一个放在 Archive/Strings。让 Build.vt、Reverse 和所有已经读取的字节相同。在第一次接触提供者前，确定性求值在两个仓库中给出的下一个请求必然相同。只允许一次精确寻址时，两个不同地址不可能同时命中。逐目录搜索会把路径搜索顺序、遗漏的候选和新增的同名工程引入构建条件。

实验把两种输入分开。

1. 发布者给出本次选定的物理来源。每个来源只读 Project.vt。Verto 执行 Provide，形成身份到来源以及公开片段到相对文件的绑定。相同身份在一次发布中只能出现一次。两个次序都拒绝同一冲突。未发布的目录不参与竞争。
2. 构建收到一个固定的发布结果。按逻辑键首段取一片元数据，Verto 用既有的 FilePairs、Put、Find 和 BoundValue 从绑定中取值。宿主校验实际选中声明的摘要，按请求读取对应字节。同一物理文件在一次构建中只读一次。生成器的文件请求和普通目标共用这套供给。

[providers.txt](providers.txt) 记录重现实验用的 17 个物理来源，没有从名称到路径的手写对应表。最小构建只需显式发布两个来源。首次发布完整集要读全部 17 份声明。构建 Reverse 时只取两个提供者的声明和两个源码文件，另读 Build.vt。移动或修改声明要重新发布，修改实现则直接改变相应的输入字节。没有更改通知时，新出现的目录无法自行加入既定发布集。

## 片段位置也要归提供者

仓内 34 条导入之外还有 14 处原文引用，涉及 13 个不同的片段。公开原文允许使用者把字节放回自己的作用域和规则顺序中。只借用原文时，提供者的 Main 与它的导入不参与装配。

| 使用者 | 提供者 | 公开片段 |
|---|---|---|
| Compiler | Evaluator | Context |
| Layout | Reader | Syntax、Lex、Paths、Identity、Expression |
| Layout | Evaluator | Context、Match、Select、Apply |
| Choice | Addi | Translate、Bits |
| Choice | Compiler | Fields、ISA |

~~~verto
Provide () => ("Compiler",(
    ("ISA","Machine","ISA.vt")
    ("Fields","Machine","Fields.vt")
))
~~~

~~~verto
Instruction (()) => ((),"/Compiler/Public","ISA")
~~~

前者来自 Compiler，后者来自 Choice。提供者可把 ISA 移到 Backend/Encoding.vt。Choice 仍只知道 Compiler 和 ISA。onlySub 只需要 Fields，所以不会读取 ISA。移动和改名实验在旧地址放了另一份合法实现，以便检测误读。

## 扁平化丢失的是哪一个边界

如果只传 Compiler/Machine/ISA.vt，Machine 有两种解释。它可能是 Compiler 的本地目录，也可能是一个子工程名称。最长前缀法在给定发布集里可以确定地选中一个来源，增加子工程后却会悄悄改变原有请求的含义。

| 实验请求键 | 精确含义 |
|---|---|
| Compiler/Local/Machine/ISA.vt | 在 Compiler 内部读取 Machine/ISA.vt |
| Compiler/Machine/ISA.vt | 从 Compiler/Machine 工程读取 ISA.vt |
| Compiler/Public/ISA | 取 Compiler 公开的 ISA 片段 |

Local 和 Public 是本实验为了适配现有扁平键而保留的子路径分隔词。没有修改词法或语法。若后续让通信直接保存工程身份与余下结构的配对，可再检查这两个词是否必要。现有键也没有请求者身份，所以本实验能验证这批声明不再引用其他工程的物理路径，不能禁止任意新程序自行拼出其他工程的本地键。

## 代价与验证

同一颗种子、相同目标和同一 RV64I 运行器。表中包含各次供给轮次与 Verto 定位程序的指令，排除宿主 Python 和文件系统时间。末列另加实际使用的提供者各发布一次的指令。调用者事先选定发布集，表中的最小发布集根据完成的构建记录统计。

| 目标 | 原目录绑定 | 已发布后 | 计入所用声明首次发布 |
|---|---:|---:|---:|
| reverse | 304,365,363 | 260,081,912 | 278,215,779 |
| position | 198,554,718 | 166,398,841 | 170,534,646 |
| core | 5,862,165,791 | 5,863,661,164 | 6,179,179,844 |

Build.vt 从 810 缩至 697 字节。发布全部 17 份声明另需 742,487,532 条指令。定位程序单独编译，包含读取器、求值器及装配代码，ELF 为 793,592 字节。以上表格均不含构建这个工具本身的开销。该程序通过实验目录中的 Assembly 副本构建，没有被链接到任何目标中。15 个目标的 ELF 都与原版逐字节相同。

[Publish.vt](Publish.vt) 给出声明求值和查询。[view.py](view.py) 保存发布结果、校验文件、驱动字节协议和生成器。[check.py](check.py) 验证冲突、旧位置诱饵、相同文件的不同实例、声明失效、无关内容排除和独立复现。独立包保留用作宿主目录标记的已选 Project.vt，编译时只读客体实际请求的声明。现有 C 供给程序可从这些包重新构建，无需原始位置或发布程序。

实验只处理列出的单目标构建，批量清单由测试驱动给出。缓存测试复核输入变化，正式缓存还需绑定编译器、运行器和产物的完整性。实验假定构建期间源码与发布集稳定，不处理并发变更。结果覆盖工程定位、声明和生成目标，全仓其他测试的历史失败不在实验范围内。

## 复现

在含有基线历史的 Verto 仓库根目录运行。需要 Linux、Git、tar、C 编译器、Make 和 Python 3.10 或更新版本。默认只运行 Reverse 和边界实验。全量模式从基线和实验分别构建 15 个目标，另用原始供给程序独立重建 reverse、core、mixed、onlySub。源码夹具与正常编译工具分开放置。

~~~sh
python3 -B document/experiment/provision/lab.py
python3 -B document/experiment/provision/lab.py --all -j 2
~~~

终端首行给出实验目录，也可用 `--out` 指定一个新的目录。里面的 source 是改写后的实验源码，latest 是结果与逐键记录，package-目标名 是独立输入包。

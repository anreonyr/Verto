# 一个工程怎样找到另一个工程

[Reader](../source/Language/Reader/source/Group.vt) 的 `Header` 处理缩进，[Machine](../source/Language/Compiler/source/Machine/Elf.vt) 的 `Header` 产生 ELF 文件头。二者若在同一作用域，添加一条宽泛的后备规则就可能改变另一方的行为。反过来，[Layout](../source/Language/Layout/Project.vt) 生成的 `Library` 必须和 `Quote.vt` 中的后备分支竞争匹配，顺序也必须保留。

因此，先判断哪些分支需要共同匹配。一个工程实例拥有一个名称环境，内部片段有序，其他实例只通过显式导出的名称访问它。**文件决定从哪里取字节，实例决定名称属于谁，入口决定这次执行什么。**

## 工程目录

[Build.vt](../source/Build.vt) 里的一条目标规则就能说明目标、实例和路径的区别。

~~~verto
reverse ~ => (("Examples","Reverse"),"Run",~)
~~~

| 名字 | 谁使用它 | 移动目录时是否变化 |
|---|---|---|
| `reverse` | 构建命令选择的目标 | 不变 |
| `Reverse` | [装配](../source/Language/Assembly/source/Compose.vt)用来确定私有名称的工程实例 | 不变 |
| `Examples/Reverse` | [定位规则](../source/Language/Assembly/source/Paths.vt)选定的物理地址 | 改这里 |
| `Main` | 在 Project.vt 中执行的声明入口 | 不变 |
| `Run` | 从实例导出的程序入口 | 不变 |

例如 `Reverse` 里的 `Sequence` 导入仍指向根层的 Sequence。新增 Examples 这一层不会把它改成 Examples/Sequence。物理地址不同的两份同名工程可以共存，解析只访问本次绑定指定的那份。缺省时从实例地址推导位置。更换物理分组时，要更新直接引用它的位置。若有其他工程按路径借用源码，也要更新相应片段地址。

## 物理嵌套从哪里来

| 物理地址 | 中间层 | 对应的实现片段 |
|---|---|---|
| `Examples/Reverse` | Examples 只分类 | [source/Examples/Reverse/source/Main.vt](../source/Examples/Reverse/source/Main.vt) |
| `Language/Compiler/Image` | Compiler 是工程，Image 只分组源码 | [source/Language/Compiler/source/Image/LinkImage.vt](../source/Language/Compiler/source/Image/LinkImage.vt) |
| `Language/Layout/Export` | Layout 和 Export 各有声明 | [source/Language/Layout/source/Export/source/Main.vt](../source/Language/Layout/source/Export/source/Main.vt) |

[供给程序](../tool/supply.c)从源码根沿给定地址逐段打开目录。普通目录直接进入下一段。遇到普通文件 `Project.vt` 才建立工程边界，声明在原地读取，实现和子工程进入该工程的 `source/`。对没有 `source/` 的早期平铺工程，仍可直接读取声明旁的片段，不能从那里进入子工程。存在 `source/` 时缺少片段就报错。单独构建子工程只核对沿途标记，不执行父声明。

普通目录不创建工程实例。源码根下的分组只能通往工程，例如 `Examples` 不能直接提供片段。进入某个工程的 `source/` 后，普通目录也能存放显式选取的片段。例如 [Compiler](../source/Language/Compiler/Project.vt) 的 `(~,"./Index","Names.vt")` 取出 `Language/Compiler/Index/Names.vt`，其规则与 `Main.vt` 同属 Compiler。目录不会被整批读取。

没有标记的 `source`、`test` 是保留的结构目录，避免缺失父工程时把残留源码或测试夹具读成分组。目录段允许 ASCII 字母、数字、下划线和连字符，不能以数字开头，也不能只写一个下划线。空段、点段、回退、符号链接和非普通文件标记都会被拒绝。

[测试发现](../test/run.py)可以按地址 `Examples/Reverse`、分组 `Examples` 或检出路径 `source/Examples/Reverse` 选择范围。测试运行器不执行 Build.vt，也不按实例名反查物理目录。[搬迁测试](../test/test_folders.py)验证了同名目录、子实例继承、旧缓存失效和两种路径的对应。

仓库有 18 份工程声明。包括[诊断用的 Origins](../source/Language/Origins/Project.vt) 在内，16 份位于工程层级的根部，另两份是 [Choice/Lift](../source/RV64I/Choice/source/Lift/Project.vt) 和 [Layout/Export](../source/Language/Layout/source/Export/Project.vt)。[工程划分](scopes.md)记录了保留这些边界的依据。

### 同一名称在哪个范围内解析

[Paths.vt](../source/Language/Assembly/source/Paths.vt) 中的 `Relative` 按同一套相对地址规则解析导入和片段。导入从实例地址出发，片段从物理地址出发。

| 使用者 | 导入 | 解析到 |
|---|---|---|
| [Reverse](../source/Examples/Reverse/Project.vt) | `(("Library","Sequence"),"Rev","Reverse")` | 同层实例 `Sequence`，本地使用 `Reverse` |
| [搬迁测试](../test/test_folders.py)中的 App | `("./Inner","Echo","Run")` | 子实例 `App/Inner`，本地使用 `Run` |
| [Choice/Lift](../source/RV64I/Choice/source/Lift/Project.vt) | `(("Library","/Sequence"),"Cat Has")` | 根层共享实例 `Sequence` |

普通名称从当前实例所在层开始，`./` 从当前实例自身开始，`/` 从根层开始。后面都可以继续写多段。每种引用只产生一个地址。若 App 缺失 Inner，即使根层也有 Inner，构建仍然失败。跨层回调可以显式绑定端口。目录没有赋予任何私有名称的访问权。

`Build.vt` 中的根实例、绑定表中的实例和物理地址、端口的目标实例都使用规范地址，例如 `Layout/Export`。它们已经从根开始，无需相对前缀。端口表的左侧保留导入处的端口拼写，不含物理分组。生成器名称依旧指向 Build.vt 中的普通目标，例如 `link ~ => (("Language","Layout/Export"),"Main",~)`。

## 物理前缀在哪里声明

目标与直接导入都可用一对字符串表示地址。第一项是相对于源码根的物理分组，第二项是原有的实例名或端口。普通字符串仍然有效。两种写法都通过工程声明返回普通串，词法和分组规则不变。

`("Library","Sequence")` 定位的物理地址是 `Library/Sequence`，共享实例名仍为 `Sequence`。普通 `"AB"` 是两个字节，`("A","B")` 是两条字节串。[Reference](../source/Language/Assembly/source/Paths.vt) 通过首项的形状区分两者，单字符分组名也保留完整的串结构。

### 同一实例经两条路径到达

先在实例空间应用端口重定向和相对地址，再从逻辑根逐段推导物理位置。重定向把端口交给指定实例，原端口的默认分组随之失效。显式绑定覆盖该层的默认位置，声明入口和端口表只对这一层生效。即使有覆盖，局部前缀也必须是合法的规范地址。

| 声明或导入 | 实例 | 默认物理位置 |
|---|---|---|
| `("G","Kit")` | Kit | G/Kit |
| Kit 引用 `"./Leaf"` | Kit/Leaf | G/Kit/Leaf |
| 直接选取 `("G","Kit/Leaf")` | Kit/Leaf | G/Kit/Leaf |
| 上面两种 Leaf 引用 `"Peer"` | Kit/Peer | G/Kit/Peer |
| Leaf 引用 `"/Shared"` | Shared | Shared |

无须先运行 Kit 的声明才能知道 Leaf 的同层地址。子端口与嵌套实例的同层端口继承当前根的分组，顶层同层端口和绝对端口开启新的根。若另有显式绑定把 Kit 放到 Else，前四行的 G/Kit 都替换为 Else。单独绑定 Kit/Leaf 只移动它的子树，不移动 Kit/Peer。

[Visit](../source/Language/Assembly/source/Visit.vt) 在下降前记下实例及其有效根分组。再次进入同一实例，先核对分组，一致时结束这条访问，冲突时拒绝整个装配。仅对比当前文件仍不够，同一个叶子的来源即使被覆盖，它要访问的同层实例仍可能不同。两个不同的实例仍可显式挂在同一目录上，共用文件字节并拥有各自的私有身份。只有真正访问的实例可出现在显式设置中。

一条直接导入只定位一次，随后才展开多个导入名。直接传入完整工程包的旧入口已经给定文件，与按需寻找文件的入口分开。原始片段的路径继续相对物理目录解析，生成结果的键继续使用逻辑实例。宿主只按请求键取字节。

## 按需输入

每个工程目录只约定一份 `Project.vt`。默认执行其中的 `Main ~`，它依次返回有序片段、共享原子、导入和导出。以下是 [Reverse](../source/Examples/Reverse/Project.vt) 的完整声明。

~~~verto
Main ~ => (("Main.vt"),"",((("Library","Sequence"),"Rev","Reverse")),"Run")
~~~

[Run](../source/Examples/Reverse/source/Main.vt) 只调用本地名 `Reverse`。导入三元组把这个名字指向 `Sequence` 的 `Rev`。同名导入可以写成 `(("Library","Sequence"),"Cat Rev")`。工程声明和实际程序分别求值，二者都可定义名为 `Main` 的规则。

从空记录开始，编译器在 [Visit.vt](../source/Language/Assembly/source/Visit.vt) 中反复求值。下面列出实际的三批文件请求。

| 已知事实 | 新请求 | 原因 |
|---|---|---|
| 目标根是 Reverse | `Examples/Reverse/Project.vt` | 取得根的局部声明 |
| Reverse 导入 Sequence | `Library/Sequence/Project.vt` | 找到提供者自己的声明 |
| 所有可达声明齐备 | `Library/Sequence/Operations.vt`、`Examples/Reverse/Main.vt` | 只读取选定片段 |

`Sequence` 自己声明 `Operations.vt`。如果它更换文件名，修改自己的声明即可。未选中的工程即使声明损坏也不会被打开。初始的 `Build.vt` 仍是整份读取和解析的。按需粒度是可达实例和它选择的片段，已声明但未使用的导入也要检查。

## 实例怎样绑定

默认实例名、目录名相同，导入端口直接指向同名实例。需要替换时，目标提供一张稀疏表。每项写成 `(实例,目录,声明入口,局部端口绑定)`。下面的规则可以独立放入另一个源码根的 `Build.vt`。

~~~verto
test ~ => ("App","Run",(
    ("App","App","Main",(("A","Left"),("B","Right")))
    ("Left","Lib","Main",~)
    ("Right","Lib","Main",~)
))
~~~

`App` 从端口 A、B 各导入一次 `Value`。两端都由 `Lib` 的同一份源码供给。若 `Value` 返回私有标签，两次结果有不同身份。把 B 也绑定到 Left 并删掉 Right，那两个结果就有同一身份。两种情形都只读取一份 Lib 声明和一份片段。[测试](../source/Language/Assembly/test/test_demand.py)实际编译并执行这两种程序。

- 端口替换只作用于拥有它的实例。上级可为另一个实例单独指定绑定，当前实例不会自动继承调用方的名称。
- 重复实例、重复端口、未到达的显式实例和没有对应导入的端口都会失败。共享提供者用同一实例名引用。
- `Visit` 先记下实例再沿导入向下访问，重复到达时停止展开。全部实例登记后再解析引用，所以允许跨实例递归。
- 物理目录在同一源码根下。多级关系通过导入递归展开。这里不需要扫描未引用的工程，也不做包版本选择或自动下载。

### 同一棵源码树挂两次

假设 Kit 导入 `./Leaf`，Leaf 再导入 `./Item`。把 Kit 挂到 Left 和 Right 两个实例后，两个分支仍可独立配置。

| 实例地址 | 默认读取的物理工程 | 私有名称的所有者 |
|---|---|---|
| `Left/Leaf/Item` | `Kit/Leaf/Item` | `Left/Leaf/Item` |
| `Right/Leaf/Item` | `Kit/Leaf/Item` | `Right/Leaf/Item` |

[Location](../source/Language/Assembly/source/Paths.vt) 从根到叶应用每层的显式绑定，缺省时在父实例的物理位置后附加本段名称。子实例默认运行自己的 Main，使用自己的端口。只有物理前缀沿树传递。每条显式绑定都必须对应依赖图中实际到达的实例。

1. 保留默认值时，两棵树只读取一份物理文件，私有标签不同。
2. 将 Right 的绑定写成 `("Right","Kit","Main",(("./Leaf","Left/Leaf")))` 后，两端使用同一个 Leaf 实例，私有标签也相同。
3. 仅为 `Right/Leaf/Item` 指定 `("Right/Leaf/Item","Other","Pick",~)` 可以替换右侧叶子的来源和声明入口，左侧不变。若已绑定为共享 Leaf，右侧独立叶子不可达，此项会被拒绝。

[嵌套测试](../source/Language/Assembly/test/test_nested.py) 编译上述三种情况，还覆盖父子递归、私有名称、同名提供者、缺失标记和生成器冲突。片段表达式中的外部来源也使用上述三种写法，但相对基准是当前**物理目录**。它取的是字节，没有经过端口替换。

## 从拼写到身份

[工程装配](../source/Language/Assembly/source/Compose.vt)分两遍做名称解析。

1. `IndexUnits` 读取每个模块的有序片段。`Collect` 收集本地声明，`DeclareUnit` 同时登记共享原子与待解析的导入。`Expose` 从名字表选出公开绑定。此时允许出现尚未读到的提供者。
2. `Resolve` 沿公开接口取得入口与导入的原声明。`BindingsOf` 解析全部局部名称，`CompileAll` 用得到的名称表处理定义和引用。`LocateEntry` 要求所选的导出最终确实拥有规则头。

例如两个库各有一条名为 `Pick` 的私有规则。两者都可以导出 `Value`，使用方把它们分别绑定为 `A` 和 `B`。交换库的出现顺序仍得到 `AB`，交换这两条绑定才得到 `BA`。同一个模块的多个 `Pick` 分支按声明顺序逐个尝试，先命中者胜出。

| 情形 | 可见性与行为 |
|---|---|
| 模式参数、捕获和内层声明 | 保留原来的词法范围。右侧先查模式局部绑定，再查模块环境 |
| 同一模块中的规则头 | 可前向引用，同名多条分支合成有序候选 |
| 跨模块递归 | 两边各自有定义并显式互相导入时成立。只靠别名绕一圈的导出链会被拒绝 |
| 数据 Key | 可单独导出、改名、匹配。没有规则定义的 Key 可以用于构造数据，不能作为程序入口 |
| 共享原子 | 适用于约定同一拼写的协议，如 `Hit` 与 `Absent`。需要所有权隔离的标签应本地声明后导出 |
| 缺失与冲突 | 缺失文件、缺失提供者、私有导入、同层重复绑定、未定义的导出均失败，包括未使用的导入 |
| 连接依赖 | `Join (xs,ys)` 和其他调用一样，需要本地声明或导入。[Fragments](../source/Language/Reader/source/Group.vt) 只展开已知前缀。即使导入了 Join，`(xs ys)` 仍会被拒绝 |

再导出保留原始定义。可沿着 [Flip、Reverse 和 Rev](bindings.md) 逐步检查来源。例如独立的 `Text/Project.vt` 可以只写下面这条规则。其他工程从 `Text` 导入 `Reverse` 时得到原来的 `Sequence.Rev`。

~~~verto
Main ~ => (~,"",((("Library","Sequence"),"Rev","Reverse")),"Reverse")
~~~

### 为什么内部键要保留边界

名称表使用平坦键，`#v` 比较 Form 会忽略分组。直接把 `("AB","C")` 和 `("A","BC")` 用作键会丢掉边界。`OwnedKey` 在字节 253 后写入模块名、零字节和本地拼写。两个例子因此能分开。局部声明位置以含 252 和模块名的路径为起点。运行时与后备分支另用 254 和 255。普通引入只改变本地拼写，定义体和原始身份始终只有一份。

## 生成步骤也是一次工程求值

[Supply.vt](../source/Language/Assembly/source/Supply.vt) 中的 `Part` 只需要处理四种输入。下表中的空串是普通的模式分界。

| 片段表达式 | 用途 |
|---|---|
| `"Main.vt"` | 读取本工程 source 中的文件 |
| `(~,"/Language/Compiler/Machine","ISA.vt")` | 取另一目录的字节，放入当前作用域或作为数据。不会导入 Compiler 的名称 |
| `(~,selectors)` | 在当前位置展开一组有序片段 |
| `(~,"link","Library.vt",((~,"./Library","Binary32.vt")))` | 求值 link 目标，用参数字节运行所得程序，把输出放入当前位置 |

最后一项来自 [Layout](../source/Language/Layout/Project.vt)。`link` 选择 [Export](../source/Language/Layout/source/Export/Project.vt)，输出的源码排在 `Quote.vt` 前面。目标 `map` 与 `mixed` 共享这一过程，分别选择 `Report.vt` 和 `Compile.vt` 收尾。

[Choice](../source/RV64I/Choice/Project.vt) 更能说明为何顺序属于工程。指令选择器既是编码规则，也是生成操作目录的输入。

~~~verto
Instruction ~ => (~,"/Language/Compiler/Machine","ISA.vt")
Selectors ~ => (Instruction ~,"Sub.vt")
~~~

同一个 `selectors` 值在规则列表中用 `(~,selectors)` 展开，又在 `(~,"lift","Catalog.vt",(("symbols") selectors))` 中传给提取器。改变这一个值就同时改变编码器和提取器。`onlyAdd`、`onlySub` 覆盖两种单独选择。源码片段间插入换行以隔开行注释，生成器的参数按原字节连续拼接。

`Parts` 先展开参数，`Generate` 再挑最内层尚无结果的步骤，递归调用原来的 `Goal`。生成器有自己的根和绑定。其 ELF、输入字节和回填键由 Verto 给出。回填键使用保留的 `@/` 前缀，再依次写目标、完整实例地址和槽名，例如 `@/audit/Choice/Catalog.vt`。物理工程名不能以 `@` 开头，因而多层源码路径不会被当成已经生成的结果。同一实例内的槽名只许声明一次。普通导入可以相互递归，生成器若直接或间接需要尚在生成的自身，则无法提供第一份结果，构建失败。

## 哪些职责留给宿主

[编译器入口](../source/Language/Compiler/source/Main.vt) 在首字节为 1 时处理按需请求。后面按顺序放目标、Build.vt 和零到多对键与值，每项都用十进制字节长度、冒号、原文、逗号封装。[供给程序](../tool/supply.c) 只处理以下响应。

| 首字节 | 其余数据 | 宿主动作 |
|---|---|---|
| 0 | ELF | 输出成品 |
| 1 | 以零结尾的文件键序列 | 逐个读取并追加到记录 |
| 2 | 零结尾的结果键、转义的输入、生成器 ELF | 使用 RV64I 运行器执行并追加结果。输入中的零编码为 0 1，0 0 结束输入 |
| 3 | 目标名列表 | 供批量构建逐个调用，列表由 `all ~` 给出 |

宿主不解释工程声明。现有 Linux 适配只接受由分类目录、工程名和文件名构成的输入键，拒绝隐藏段、越界路径、符号链接和重复请求。允许读取源码根内符合约定的文件，不能把名称可见性当成文件权限隔离。请只使用可信源码、种子和记录。

输入记录是本次求值的快照。把完整的 `.src` 再交给运行器会直接使用已有答案，输出带首字节 0 的 ELF。独立复核生成器需要从空记录再构建一次。`make replay` 采用后一种方式。每轮会从累计输入重新求值。再次构建同一目标时，可以[用上次的记录检查输入](testing.md#跨次复用)。复现使用的第三代永远从空记录开始。

兼容入口仍可处理普通单文件以及首字节为 0 的完整工程包。它们与按需入口共享 [Arrange](../source/Language/Assembly/source/Compose.vt)。[解释器](../source/Language/Interpreter/source/Main.vt) 本身按需构建，运行时接受单文件和完整包。要求生成 RV64I 程序的交互由编译器完成。

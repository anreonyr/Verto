# 工程位置由哪一层决定

[Build.vt](../source/Build.vt) 选择目标、根实例和程序入口。每个 [Project.vt](../source/Examples/Reverse/Project.vt) 声明直接需要的实例。显式绑定仍可以为某个目标改变工程来源、声明入口或端口。主机的 [supply.c](../tool/supply.c) 只打开编译器给出的文件键。

~~~verto
reverse ~ => (("Examples","Reverse"),"Run",~)
~~~

构建 Reverse 不需要在 Build 中再写一遍 Sequence。Reverse 自己声明导入。

~~~verto
Main ~ => (("Main.vt"),"",((("Library","Sequence"),"Rev","Reverse")),"Run")
~~~

这是一对普通的串。第一条指定物理分组，第二条指定实例端口。`Library/Sequence` 只在取文件时出现。装配后的规则身份仍由 `Sequence` 和 `Rev` 决定。裸字符串端口、批量导入和改名仍然有效。

## 从编译器走到求值器

1. `core` 选择 `("Language","Compiler")`。Compiler 直接导入 Assembly 的 Project 和 Demand。
2. [Assembly](../source/Language/Assembly/Project.vt) 自己导入 Evaluator 的 ReadRun，用它执行工程声明。
3. [Evaluator](../source/Language/Evaluator/Project.vt) 自己导入 Reader、Exact、Table。它们也可能从别的分支到达。相同的实例和有效分组只处理一次。
4. Compiler 还读取 Evaluator 的 Context.vt 原文。它进入 Compiler 的作用域，文件共享与导入规则有各自的用途。

新增或删除某一层的直接依赖时，不必维护目标的传递依赖清单。更换共享提供者的物理分组仍要调整直接写出该位置的使用者。跨工程引用原文的地方也要同步调整。一次性改挂可以由上层显式指定。

## 为什么不能沿第一次访问的路径推导

假设 App 同时导入 `("G","Kit")` 和 `("G","Kit/Leaf")`。Kit 又导入 `"./Leaf"`，Leaf 导入同层的 `"Peer"`。可以先直接到达 Leaf，也可以先到达 Kit。如果装配器只记录已经走过的父目录，两个次序可能分别读到 `Kit/Peer` 和 `G/Kit/Peer`。

[Paths.vt](../source/Language/Assembly/source/Paths.vt) 从完整实例地址的根开始，逐层应用固定的显式绑定和本地默认分组，不依赖访问历史。两条路线都到达 `G/Kit/Peer`。不需要为此打开 Kit 的声明。[Visit.vt](../source/Language/Assembly/source/Visit.vt) 在深入依赖前记录实例和有效根分组。再次相遇时先比较两者，再停止展开。分组矛盾时拒绝构建。显式绑定根实例会统一这棵树的根分组。叶子上的绑定只替换相应子树。

[定位测试](../source/Language/Assembly/test/test_demand.py) 给错误目录也放了一份有效程序，两者输出不同。它检查两种访问顺序、菱形冲突、显式覆盖、单字符分组、双字符旧端口和缓存失效。[搬迁测试](../test/test_folders.py) 对照成对地址与显式绑定的输出，覆盖多层分组和无效路径。

## 四类物理目录

| 目录 | 独立工程 | 归属 |
|---|---|---|
| Library | Sequence、Exact、Table、Octets、Structure | 通用串操作、结构比较、平键查找、字节转换和结构自描述。Structure 目前没有仓内工程直接导入 |
| Language | Reader、Evaluator、Assembly、Interpreter、Compiler、Layout、Layout/Export | 规则读取、执行、工程装配和语言入口。Export 是构建 Layout 前可以独立运行的生成器 |
| RV64I | Addi、Choice、Choice/Lift | 单条指令编码和有限范围的指令选择。Lift 将选择器转成操作目录 |
| Examples | Position、Reverse | 出现位置、局部替换和导入改名的最小用例 |

17 个工程和 34 条直接导入关系都保留了。四个目录本身没有声明。[Layout](../source/Language/Layout/Project.vt) 将 28 个本地文件分置于根入口和 6 个普通目录中。Reading、Space、Matching、Storage、Emission 和 Library 只表达归属。规则仍按照声明中选定的次序竞争匹配。Projection 先于共享的 Select，生成的 Library 先于 Quote 中的后备分支。Binary32 是生成输入，ProjectFields 留给使用者按需追加。

## 位置的构建成本

采用相同的装配实现、同一颗新种子及同一供给程序。下表统计一次全新构建中所有请求轮次的 RV64I 指令之和。首列还原 `1327d8f` 的工程位置，保留当时已经分组的两个示例。中列把目录重排后所有可达实例的绑定集中写入 Build.vt。末列是本次实现。三列相应目标的 ELF 完全一致。

| 指标 | 原目录 | 集中绑定 | 局部声明 |
|---|---:|---:|---:|
| Build.vt 字节 | 917 | 1,563 | 810 |
| core | 5,765,157,992 | 6,100,623,456 | 5,862,165,791 |
| reverse | 298,651,316 | 531,974,038 | 304,365,363 |
| position | 198,064,733 | 369,332,483 | 198,554,718 |

与集中绑定相比，局部声明使三个目标的构建指令数分别减少 3.91%、42.79% 和 46.24%。与原目录相比，分别增加 1.68%、1.91% 和 0.25%。每轮仍会读取整个 Build.vt，装配也要读取直接导入中的物理前缀。这里没有用运行时间推算指令数。

把定位代码本身的开销也计入后，与 `1327d8f` 相比，core 从 1,218,480 增至 1,247,336 字节，interpret 从 710,384 增至 739,240 字节。二者都包含 Assembly。其余 13 个命名目标的 ELF 逐字节一致。整理目录不会令原始请求记录保持相同，因为 Build.vt、工程声明和物理文件键都发生了改变。

## 升级顺序

以下命令复核局部定位改动，终点固定为仍使用空括号的 `c867df5`。旧记录的 `1327d8f` 和 `0b428b6` 无法从当前历史取回。下面改用可复现的 `5e7ef3c` 和 `409f98b`，上文的历史测量仍按原版本标注。先在原目录中编译 `409f98b` 的新定位规则，再用它读取成对地址。后续的[空串迁移](empty.md#从旧种子重建)会改变种子。

直接把 `c867df5` 的 `Build.vt` 交给 `5e7ef3c` 时，首次请求即退出 1。过渡版返回 `Language/Compiler/Project.vt`。两次完整输入分别为 87,998 和 88,479 字节。得到的两份 ELF 都是 1,247,336 字节，SHA-256 为 `fa7229bfbbdbe718c3089f37f652ee5ac2e68a1e4ba3b1ef0f03ddcb1aeaf1df`。以下单段复核信任 `5e7ef3c` 种子，其 SHA-256 为 `ae8f2e7311f741bfa964aa6ebd4324f4fc299b35a4581e5f90ee0465502306c6`。[完整复核](origin.md)则从平铺种子生成它。

~~~sh
set -eu
make build/run build/supply
work=$(mktemp -d)
git archive 409f98b69c7bf07426d9b5609410e09bd3641ab7 source > "$work/stage.tar"
tar -xf "$work/stage.tar" -C "$work"
git show 5e7ef3c07b761791a6dbd9ebbbb8837c1a18fb3e:tool/seed.elf > "$work/before"
build/supply "$work/before" "$work/source" core "$work/old.src" > "$work/stage"
end=c867df5309c0ace4086af0e886ceb9d03072809c
mkdir "$work/grouped"
git archive "$end" source > "$work/grouped.tar"
tar -xf "$work/grouped.tar" -C "$work/grouped"
build/supply "$work/stage" "$work/grouped/source" core "$work/new.src" > "$work/after"
cmp "$work/stage" "$work/after"
git show "$end:tool/seed.elf" > "$work/expected"
cmp "$work/after" "$work/expected"
~~~

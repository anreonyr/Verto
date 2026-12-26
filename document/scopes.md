# 哪些目录需要自己的工程

以 `39df200` 的 21 份声明为起点，逐项检查[目标](../source/Build.vt)、导入、片段来源和生成步骤。保留 17 个工程。减少的四份声明都在 [Compiler](../source/Language/Compiler/Project.vt) 内。

判断一个目录是否需要 `Project.vt`，先看它需要独自完成什么。能单独执行的入口、要让其他工程导入的规则、不能与外层同名规则一起匹配的分支，都有保留独立名称环境的理由。文件多、目录深和实现分阶段本身都不足以推出一份声明。

## 从一条编译路径看边界

[Main.vt](../source/Language/Compiler/source/Main.vt) 把输入交给 `Binary`、`Native` 和 `LinkImage`。沿着这些名字找下去，原来要在五份声明之间来回确认哪些名称可以相见。

| 原工程 | 原来的直接导入者 | 现在从哪里读 |
|---|---|---|
| Compiler/Tree | Compiler | [Select.vt](../source/Language/Compiler/source/Tree/Select.vt) 将规则编成候选链 |
| Compiler/Machine | Compiler、Compiler/Image | [Lower.vt](../source/Language/Compiler/source/Machine/Lower.vt) 生成机器操作 |
| Compiler/Image | Compiler | [LinkImage.vt](../source/Language/Compiler/source/Image/LinkImage.vt) 计算位置并组织输出 |
| Compiler/Index | Compiler/Tree、Compiler/Image | [Names.vt](../source/Language/Compiler/source/Index/Names.vt) 提供两处都用的索引 |

四组规则都没有独立目标。表中所有调用者都在 Compiler 里。迁入的 11 个文件逐字节不变。加上 Main.vt 共 69 个不同规则名，再计入从 Evaluator 读取的 [Contexts](../source/Language/Evaluator/source/Context.vt)，共 70 个。各原工程之间没有重名规则，也没有与现有导入或共享符号冲突的规则。四组实现中没有需要跨工程保留的局部 `!` 声明。原 Tree 声明中的 `Yes`、`No` 没有被这些规则使用。

现在由 Compiler 一次选取片段，仍然只导出 `Main`。例如下面两项使用[已有的片段表达式](project.md)。

~~~verto
((),"./Index","Names.vt")
((),"Evaluator","Context.vt")
~~~

第一项向下取文件，第二项在同层的 Evaluator 目录取文件。两者都把规则放进本次编译的 Compiler 实例。规则按声明给出的顺序参与匹配。以后在 Tree 和 Machine 新增同名规则时，它们会共同匹配，这是合并后要留意的变化。

[Choice](../source/RV64I/Choice/Project.vt) 也读取 Machine 的 Fields.vt 和 ISA.vt。它取的是原始字节，在自己的作用域中把 `RV64I` 的 ADD 和 SUB 分支放在一起。两个文件的请求键保持不变。[测试](../source/RV64I/Choice/test/test_audit.py)核对了 Choice 实际取到的两份文件。

**兼容范围**　`Compiler/Index`、`Compiler/Tree`、`Compiler/Machine` 和 `Compiler/Image` 已经不能用作实例导入。旧的外部调用者若依赖它们的导出，需要迁移。在独立工程中导入 `Compiler/Index` 的 `Lookup`，旧版能构建，新版明确拒绝。片段不会自动带入原工程的依赖。若确有独立的规则调用者，应重新评估相应的导出边界。

## 为什么还保留 17 个工程

| 工程 | 保留理由 |
|---|---|
| Compiler、Interpreter | 各自有可执行入口。两边都有 Select、Match 和 Apply 等实现文件，同名文件里的规则分别执行和生成代码 |
| Addi、Choice、Layout | 各有构建目标。Choice 选择指令子集，Layout 在不同目标中选取不同结尾。声明保留了每条入口实际要读的片段 |
| Position、Reverse | 两个可以独立构建的示例。物理分组 Examples 没有自己的规则或声明 |
| Choice/Lift、Layout/Export | `lift`、`link` 自己可运行，也在父工程装配完成前生成 Catalog.vt、Library.vt。两个入口可以不装配父工程就运行 |
| Sequence、Table、Octets、Reader、Exact | 合并后分别有 10、6、5、6、3 个直接导入者。Sequence 的 `Has` 用 `#` 比较，Reader 的同名规则调用 `SameTree`。Reader 与 Assembly 也分别定义了 `Imports`、`Resolve`、`Symbol` |
| Evaluator、Assembly | 各有两个直接导入者。只执行规则的程序可以避开工程装配代码，测量见下文 |
| Structure | 当前没有其他仓内工程直接导入它。它有独立导出和测试。另建只导入 `Length` 的调用者，新旧版本都能对三项串返回 3。暂时保留，尚无证据表明这是唯一合适的归属 |

直接导入者按声明去重，不把读取片段和运行生成器计作导入。保留这 17 个工程是基于当前调用关系的决定。将来出现其他调用者、同名分支或新的代码裁剪能力时，可以重做同样的比较。

## 同一颗种子下的对照

本节和下一节记录 `39df200` 到 `1327d8f` 的历史测量。后来的分组迁移和定位成本见[局部定位对照](placement.md)。

在独立目录中从同一基线构造各方案，共用旧种子和支持片段目录的同一份供给程序。执行 `build/supply build/base.elf source core build/core.src`，标准输出为 ELF。统计每个方案从首次请求到产出 ELF 的五次运行器 `steps` 之和，排除宿主文件操作。输入大小取最后一轮完整请求包。下面各行都是从基线出发的独立方案。

| 自编译方案 | 读取声明 | 完整输入字节 | RV64I 指令数 |
|---|---:|---:|---:|
| 原划分 | 12 | 87,254 | 5,892,202,585 |
| 仅将 Image 并入 Machine | 11 | 86,955 | 5,804,626,013 |
| 四组合成 Machine，保留外层 Compiler | 9 | 86,572 | 5,753,377,125 |
| 四组直接归 Compiler | 8 | 86,389 | 5,719,153,805 |
| 只合并 Assembly 与 Evaluator | 11 | 87,223 | 5,947,849,987 |

五种方案的编译器 ELF 都是 1,218,480 字节。采用第四行后，源码片段仍是 35 份，读取的键从 47 个减到 43 个。总指令数减少 2.94%。只看最后一轮，指令数从 4,933,410,093 降至 4,854,232,333，运行器记录的堆用量从 1,320,382,320 降至 1,285,963,248 字节，栈用量仍为 57,760 字节。这里没有用墙钟时间估计加速比。

### 再合并一个工程会怎样

把 Evaluator 放进 Assembly 并从 Assembly 导出 `ReadRun`、`Execute`，实际能自编译。但此时构建解释器的累计指令数也从 2,901,509,278 增至 2,914,889,877。只看现有解释器的大小容易漏掉另一个代价，因为它本来就导入了两者。

为此再构建一个只需要 `ReadRun` 和输出序列化的程序。两次都输入 `Main () => (65)`，两次都打印十进制 65 和换行，执行均为 172,581 条指令。单独导入时 ELF 为 449,488 字节，合并后为 709,336 字节，多出 259,848 字节。当前代码生成会把这部分装配规则一起编入。保留 Evaluator 可以让这种调用者保持小体积。

## 如何复核

在 Linux 仓库根目录运行以下命令。第一条从种子生成三代编译器，用第一代和第三代分别构建全部常规目标，并比较输入和输出。其余命令检查目录、声明、编译器样例和固定摘要。

~~~sh
make -j2 replay BUILD_JOBS=3 policy=refresh
python3 -B test/run.py --built test/test_folders.py
python3 -B test/run.py --built Language/Assembly
python3 -B test/run.py --built Language/Compiler
python3 -B test/run.py --built source/RV64I/Choice/test/test_audit.py
for m in test/proof/*.sha256; do sha256sum --quiet -c "$m" || exit 1; done
~~~

在 `1327d8f` 那一轮，自举更新了种子摘要。旧编译器用新请求能生成新种子，新编译器用旧请求也能逐字节还原旧种子。两种输入产生不同的编译器字节，但在同一输入上两代编译器给出相同的结果。12 个常规目标及 `onlyAdd`、`onlySub` 的请求包与 ELF 都与原划分逐字节一致。

编译器的四份历史测试也迁移到了已有的单串语法。特别是 `F(xs : xs)` 与 `F (xs : xs)` 在基线已经等价，原先预期拒绝前者的断言改为比较生成字节、验证取尾结果，并要求拒绝 `F(xs : xs : xs)`。迁移后的四个测试脚本分别在新旧编译器上通过。这些检查覆盖了本次调整的路径，不能推出所有外部工程都等价。

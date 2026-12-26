# 工程请求何时才需要文件名

这个实验从 [工程身份实验](https://github.com/anreonyr/Verto/blob/904927f9a31f4f30df4148b45f0d3f4185863377/document/experiment/provision/README.md)的 17 个提供者出发，去掉独立的发布与定位 ELF、已发布索引、物理来源清单和路径中的 Local、Public 分隔词。实验用 基线树 `1bd62c0` 中的种子编译新的 Assembly。正常编译入口和已有自举证明不受影响。

## 两个相同的 Machine

考虑同一个文件名在三处出现。工程 Compiler 想用自己 Machine 目录里的文件，子工程 Compiler/Machine 想用自己的文件，Choice 只想借用 Compiler 提供的 ISA。

| 使用者写下的串 | 先确定什么 | 在测试中得到的最终键 |
|---|---|---|
| Compiler 内的 `((),"Machine","ISA.vt")` | 已选中的 Compiler 和本地片段 | `Impl/Code/Machine/ISA.vt` |
| Build 中的 `("Compiler/Machine","Run",())` | 完整的子工程身份，随后其声明选择 ISA.vt | `Impl/Machine/ISA.vt` |
| Choice 内的 `("Compiler","ISA")` | 提供者 Compiler 和它给出的名字 ISA | `Impl/Code/Machine/ISA.vt` |

规则可以让第一项和第三项取到同一份字节，同时让这份字节分别进入自己的作用域。第二项新增后，第一项的输入记录与程序保持不变。在同一个目录下放一个 Project.vt 和一份不同的 source/ISA.vt，也不会影响选择。Local 与 Public 可以作为普通子工程名。

另一个更小的反例是 `("AB","C")` 和 `("A","BC")`。两者按叶子序列比较会相等。先用第一项匹配提供者，再在它的绑定内匹配第二项，才会保留原本的分解。交换两条请求的先后顺序也通过了测试。

## 从 Choice 走到 Compiler

[Choice](Project/Choice.vt) 只写一次选择器，同时把它交给编译和目录生成。

~~~verto
Instruction (()) => ("Compiler","ISA")
~~~

[Compiler](Project/Compiler.vt) 在自己的声明里给出身份、实现根和可共享的片段。

~~~verto
Provide () => ("Compiler","Language/Compiler/source",(
    ("ISA","Machine","ISA.vt")
    ("Fields","Machine","Fields.vt")
))
~~~

[Supply.vt](Assembly/Supply.vt) 的 Part 直接按串的形状展开本地文件、有序组、生成器和提供者配对。命中配对后，先取得名字对应的声明，再把片段名交给这一份声明里的绑定。已有规则导入时复用该声明的结果。只借原文时求 Provide，不求 Main，不遍历其导入。onlySub 读 Fields，完全不读 ISA。core 的两个作用域需要 Context.vt，只发一次文件请求。

[Visit.vt](Assembly/Visit.vt) 按实例处理循环和端口，按提供者取声明。普通导入时，声明只编译一次，Provide 和目标选择的入口从同一组规则中分别求值。这避免了在不同入口中重复书写 Provide，也避免了让入口自行伪造一份不同的归属。两个实例可使用同一份实现，私有名称仍由各自实例限定。

[Paths.vt](Assembly/Paths.vt) 只对已知的名字或文件构造确切的键。宿主[读取器改动](transport.patch) 取消标记探测与隐式插入 source/。最终传输仍使用原有字节协议，递归关系在此之前已经匹配完毕。此处没有修改语言词法、语法或 # 的含义。Reader.Public 等无关规则仍保留。

## 还需要一个已知起点

实验将声明本身放在可由身份直接得到的地址。名称 Compiler 选择 `Project/Compiler.vt`，名称 Compiler/Machine 选择 `Project/Compiler/Machine.vt`。一份声明同时给出 Provide 和各个工程入口，不需要另一份指路文件。

这改变了上轮的部署条件。任意位置的工程无法只靠自报身份被尚未接触它的构建发现。每个逻辑身份只有一个规范声明位置。实现迁移只改该声明，使用者不变。移动规范声明本身则要保留入口或改变初始输入。错误身份会被拒绝，缺少声明时不会搜索其他目录。没有全仓同名扫描，也没有权限隔离的承诺。旧的扁平编译包入口仍可用，按需工程的声明格式和旧定位语义发生了变化。

## 测量

[目标明细](evidence/targets.tsv) 包含 15 个目标及程序摘要。[逐键记录](https://github.com/anreonyr/Verto/blob/904927f9a31f4f30df4148b45f0d3f4185863377/document/experiment/requests/evidence/keys.tsv) 不含头部 Build.vt，包含生成器的结果键。每项统计从空输入记录开始至得到结果的全部 RV64I 指令，包含生成器。旧发布方案还计入逐键定位。宿主文件系统耗时、首次构建工具和一次性的发布不计入日常构建。

| 目标 | 目录绑定 | 已发布 | 本次结构请求 | 相比已发布 |
|---|---:|---:|---:|---:|
| reverse | 304,365,363 | 260,081,912 | 289,733,355 | +11.40% |
| core | 5,862,165,791 | 5,863,661,164 | 6,129,368,743 | +4.53% |
| mixed | 12,426,412,169 | 12,527,896,014 | 13,594,278,242 | +8.51% |
| onlySub | 6,280,227,969 | 6,199,973,406 | 7,538,670,047 | +21.59% |
| 每个目标各一次 | 76,852,436,267 | 76,368,584,237 | 87,330,095,507 | +14.35% |

上轮发布全部 17 份声明另耗 742,487,532 条指令。把它加回一次，本轮仍更贵。当前每轮重放整个已收到的输入。只借用原文的目标需要先取得提供者声明，再读取选中的字节，后续轮次还会重放相关声明。onlySub 有 32 个键，上轮有 30 个。两者差异来自新增的两份声明。上轮由定位工具单独核对，本轮由编译器本身读取。

还试过提前处理已拿到的工程，在等待其他声明时先索取本地源码。[六项目标的对照](https://github.com/anreonyr/Verto/blob/904927f9a31f4f30df4148b45f0d3f4185863377/document/experiment/requests/evidence/schedule.tsv) 显示 mixed 与 onlySub 分别减少 2.55% 和 1.73%，core 增加 2.04%。提前放入大文件也会增加重放成本。本包选择先完成导入遍历再收集片段。

| 产物 | 上轮字节 | 本轮字节 |
|---|---:|---:|
| core | 1,247,336 | 1,279,456 |
| interpret | 739,240 | 771,360 |
| 独立发布与定位工具 | 793,592 | 不再需要 |
| 其余 13 个目标 | 各自原值 | ELF 逐字节相同 |

100 个需求程序的解释器和原生结果均符合预期，生成代码相同。另测 12 个小程序和 889 组输入，逐项核对输出、退出状态、运行指令、堆和栈记录。75 个 Layout 样例及操作目录与基线一致。三代 core 的 ELF 与输入记录分别一致，另从实际请求的闭包重建 reverse、onlySub、mixed。独立包不复制生成的槽位，只带已请求的物理输入和 Build.vt。

[书写量](https://github.com/anreonyr/Verto/blob/904927f9a31f4f30df4148b45f0d3f4185863377/document/experiment/requests/evidence/readability.tsv) 统计 Build.vt 和 17 份声明。相比上轮，非空代码行保持 188，括号对从 449 减至 435，含斜杠的字符串从 48 减至 23，总字节从 8,935 增至 9,026。使用者读到的是工程和片段，提供者需要写出自己的实现根。数字可以比较书写负担，不能单独证明更易读。

## 复现

在 Verto 仓库根目录运行。请完整克隆分支，脚本从 Git 树 `1bd62c0` 提取基线。需要 Linux、Git、tar、C 编译器、Make 和 Python 3.10 或更新版本。默认运行过渡编译、core、reverse、边界与精确寻址测试。全量模式另运行 15 个目标、自举与独立重建、解释器和生成程序对照。

~~~sh
python3 -B document/experiment/requests/lab.py
python3 -B document/experiment/requests/lab.py --all -j 2
~~~

首行列出独立实验目录，也可用 `--out` 指定一个新目录。old 使用旧工具生成过渡编译器。new 中只有 Project 下的规范声明，原有 17 个标记已移除。构建命令通过原版字节协议直接驱动新编译器与精确文件读取器，Python 只准备夹具、调度和比较结果。实验未迁移仓库原有的工程测试发现工具与旧工程夹具，也不替换生产种子。全仓历史测试不在本次验收范围内。

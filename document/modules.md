# 工程自举与验证

## 用仓库内的种子重建

~~~sh
make clean
make selfhost
sha256sum --quiet -c test/proof/generations.sha256
~~~

从 `tool/seed.elf` 开始，分别用上一代处理 [Build.vt](../source/Build.vt) 的 `core` 目标。每代都从空记录读取工程。`make selfhost` 逐字节比较种子与三代编译器，以及三份完整输入。种子与每代结果的预期摘要见 [generations.sha256](../test/proof/generations.sha256)。

[Compiler](../source/Language/Compiler/Project.vt) 导入 [Assembly](../source/Language/Assembly/Project.vt) 提供的 `Demand` 和 `Project`。[Assembly](../source/Language/Assembly/source/Visit.vt) 用 [Evaluator](../source/Language/Evaluator/source/Core.vt) 的 `ReadRun` 解释工程声明，得到一组按实例绑定的规则，再交给编译器。编译器重建自己时，由上一代执行这些步骤，不需要宿主预先列出库文件。

### 两个入口怎样复用规则

[Evaluator](../source/Language/Evaluator/Project.vt) 和 [Layout](../source/Language/Layout/Project.vt) 在各自实例里装入同一组片段。[Context](../source/Language/Evaluator/source/Context.vt) 提供上下文模式，[Select](../source/Language/Evaluator/source/Select.vt) 按源序选择候选，[Match](../source/Language/Evaluator/source/Match.vt) 处理绑定与比较，[Apply](../source/Language/Evaluator/source/Apply.vt) 重建结果。[Core](../source/Language/Evaluator/source/Core.vt) 只提供普通求值入口和观察规则。布局工程的 [Project.vt](../source/Language/Layout/Project.vt) 依次装入存储、读取、匹配、放置与生成所需的片段。文件可以分放在不同目录，仍共享同一个作用域。

装配次序决定同名分支的优先级。布局入口将 [Projection.vt](../source/Language/Layout/source/Matching/Projection.vt) 和 [Evaluate.vt](../source/Language/Layout/source/Matching/Evaluate.vt) 放在共享的 `Select.vt` 和 `Apply.vt` 之前。带未决位比较的实参先交给布局规则，已经确定的普通串沿用结构比较。遇到依赖输入的条件时，布局入口先保留待生成的分支，避免把它当作普通配对的一项。这个顺序也让最终更新保留目标、嵌套更新只传递结果。生成普通选择规则的路径见[从声明到替换](../source/Language/Layout/document/projection.md#从声明到替换)。

[Reader](../source/Language/Reader/Project.vt) 与 [Layout](../source/Language/Layout/Project.vt) 直接使用同一份 Lex、Paths、Identity。Lex 将引号内容分成每字节八位的串，收集完整数字和名称。两个入口在分组时才分别构造 Core 模式和 Layout 的位操作数。Paths 在当前层判断逗号与冒号，保留更深层分组。Identity 在分叉前记录路径，在分叉后登记并解析身份。Layout 额外读取空间声明，并在产生写回前检查物理来源。Addi 也直接使用 Rows，带负号的立即数来自 Num。独立编译器和 Lift 通过同一条 ReadProgram 规则读取外部名称行。行尾完整交给 Rows，因此首行与正文都支持 LF 和 CRLF。

## 从改造前的编译器复核种子

~~~sh
make origin
~~~

[从平铺工程重建第一版种子](origin.md)列出固定提交、信任范围和每次编译的输入。只从 `ba39d20` 读取 `seed/core.elf` 参与构建。经按需工程、前缀、单串、[局部定位](placement.md#升级顺序)、[空串](empty.md#从旧种子重建)、[字节输出](output.md#从-v11-复核种子)和[诊断](diagnostics.md#从-v12-复核种子)，逐段得到当前种子。生成最终 ELF 后再与历史种子及工作树种子比较。

[历史清单](../test/origin.sha256)记录起点和 14 组输入与产物。`make origin` 需要历史对象，单独运行。`make verify` 只使用当前工作树。若只想复核空串迁移，可从 `c867df5` 单独运行 `python3 -B test/upgrade.py`，先构建 `build/run` 和 `build/supply`。

## 如何复核整棵源码树

~~~sh
make clean
make -j2 verify
for manifest in test/proof/*.sha256; do sha256sum --quiet -c "$manifest"; done
~~~

| 证据 | 内容 |
|---|---|
| [generations](../test/proof/generations.sha256) | 种子及三代编译器 |
| [inputs](../test/proof/inputs.sha256) | 目标脚本、四份完整请求及关键输入 |
| [targets](../test/proof/targets.sha256) | 公开程序、编译器及种子 |
| [programs](../test/proof/programs.sha256) | 75 个布局样例，沿用上版摘要 |
| [baseline](../test/proof/baseline.sha256) | 64 个历史样例，沿用上版摘要 |

第三代独立执行 `all` 列举的 12 个目标并核对每个目标的完整记录和 ELF。第三代的 `lift` 和 `link` 还会单独运行，按各自工程声明的顺序重算四份 Catalog 和两份 Library，并与六条记录中的生成结果逐字节比较。[重放测试](../test/replay.py) 还运行新的 audit 和 mixed，分别核对操作目录和全部布局样例，并把两代一致的样例写到 `build/layout/` 供摘要复核。

[测试组织](testing.md)说明了各检查的归属和独立运行方式。完整输入包含 Build.vt、工程地址和生成结果，相关摘要随源码变更。旧记录应交给当时的种子重放。

在 89e1340 与 ba39d20 的对照中，reverse、position、link、lift、map、mixed 的 ELF 不变。core 和 interpret 包含新的装配代码。Sequence 以前总带上 Exact 的树比较规则，现在 Reader 单独导入 Exact。Addi 和 Choice 的规则排列随之变化。把旧描述中的 Exact 拆出并放到 Reader 之前，并把选择器按同样顺序拆成文件，就能复现 addi、audit、final、search、pairs 的新 ELF。指令行为另由独立编码与执行测试检查。

构建仅需 C 工具和仓库种子。验证还需 Python、Unicorn 与 LLVM。批量构建默认只用一个工作进程。设置 `BUILD_JOBS` 可以让不同目标同时求值，`TEST_JOBS` 控制并行测试文件数。单独开发一个程序时，直接运行 `make build/目标.elf`。

## 自举成本

本节记录 [PR #6](https://github.com/anreonyr/Verto/pull/6) 的历史实验，比较 `89e1340` 与 `1b92b36`。在当前源码树复跑时，读取和编译的规则有所变化。下列实验使用同一台 Linux x86-64 机器。先运行 `make build/run build/supply`，再运行 `python3 -B tool/profile.py`。每个目标从空记录开始。末轮重放直接送入完整记录，要求响应为零字节加上原产物，退出状态、指令分类、栈、堆和输入输出计数全相同。重放只用于测量，第三代依然必须重新请求文件和执行生成器。

### 固定输入定位开销

保留 89e1340 的三个完整输入与输出，固定原有 C 运行器。用不同编译器重放同一输入。三个目标的旧 ELF 均逐字节复现。此处的旧输入描述旧的源码树，因此可以独立于新种子体积比较工作量。堆是客体堆指针相对初值的字节差，不代表宿主驻留内存。

| 目标 | 旧指令数 | 新指令数 | 旧堆字节 | 新堆字节 |
|---|---:|---:|---:|---:|
| core | 6,123,345,444 | 2,465,205,269 | 1,499,684,736 | 929,699,592 |
| map | 16,492,141,582 | 5,052,429,419 | 3,514,961,952 | 1,646,171,568 |
| mixed | 16,187,739,831 | 4,980,976,003 | 3,457,817,712 | 1,627,324,368 |

1. `Demand → Goal → Visit → ReadRun` 每轮按当时的文件集合执行声明。缺文件时不能提前认定下一轮依赖。保留每轮执行，改为在 `StringTokens` 进入一段引号时生成一次字符表。`TakeBlock` 一次消费十字节时直接建立逆序前缀，保留短输入失败与尾部分隔符检查。
2. `CollectParts → Materialize → Arrange → CompileAll` 仍按实际路径和实例解析。生成器的 ELF 编译包含在发出运行请求的那一轮。独立的 `run` 行只包含执行该 ELF 产生源码的成本。
3. `Build → Binary` 原来逐个规则头重扫余下规则，`BuildTree` 还遍历完整且重复的头列表。现在 `GroupRows` 按首次出现记录顺序，每组逆序累积后恢复原顺序，查询同一索引区分调用与构造。`LinkImage` 的 `Measure` 检查标签唯一性，`ResolveCode` 按完整标签取址。局部名首字节仅选择候选桶，不能决定名称相等。专用的空标签、254、255 前缀及带实例名的标签都保留完整身份。
4. 固定 core 输入，先按头分组并对链接标签分桶，指令数降至 2,904,645,687，堆为 1,024,153,728 字节。再让两个阶段都使用 [Index](../source/Language/Compiler/source/Index/Names.vt)，分别为 2,506,699,409 和 968,365,392。合并读取和匹配改动后得到上表结果。

### 固定 ELF 检查运行器

相同的 3,825 字节请求固定为 329,298,189 条指令。把按 opcode 累加改为各分支局部计数，交错三次的 CPU 中位数从 2.12 秒变为 2.33 秒，每百万条约 6.44 和 7.08 毫秒。响应及计数一致。另试过缓存译码和成对执行填充指令，未见稳定收益。

用相同启动序列、四百万条同类指令和退出序列分别观察取指与译码共同成本、寄存器加法、栈读写、跳到下一条的 JALR。每种两版各六次，表中为每百万条消耗的 CPU 毫秒中位数，包含加载 ELF。各列都包含取指、译码与计数，不能解释为单个处理器部件的延迟。

| 版本 | ADD | LD | SD | JALR |
|---|---:|---:|---:|---:|
| 原版 | 7.05 | 8.99 | 7.70 | 8.17 |
| 分支计数实验 | 8.63 | 9.83 | 7.13 | 8.07 |

保留原版 `tool/run.c`。[拒绝测试](../test/test_runner.py)覆盖五类非法编码、未知操作、越界访存、错误 PC 与系统调用参数，检查退出码、输出和停止位置。

### 从空记录开始的每轮测量

下表对照 89e1340 与 1b92b36，使用相同的原版运行器。两个版本的输入树不同。CPU 时间受并发任务影响，以固定输入表判断编译器收益。运行器只报告百分之一秒，短作业的 0.00 不表示零成本。末轮重放与编译的指令数和堆用量相同。旧版重放取另一次独立构建时同一末轮输入的计数，新版用第三代从空记录构建时同一末轮输入的计数。另用 profile.py 对三个目标逐项核对完整构建与仅重放末轮的结果。

| 目标 | 轮次 | 旧指令数 | 旧 CPU 秒 | 旧堆字节 | 新指令数 | 新 CPU 秒 | 新堆字节 |
|---|---|---:|---:|---:|---:|---:|---:|
| core | 1 | 37,952,538 | 0.23 | 20,298,360 | 36,606,709 | 0.21 | 18,579,504 |
| core | 2 | 64,686,546 | 0.28 | 34,013,472 | 62,615,843 | 0.37 | 31,317,192 |
| core | 3 | 298,618,037 | 1.80 | 154,107,192 | 300,485,309 | 1.75 | 147,165,576 |
| core | 4 | 329,298,189 | 1.89 | 169,649,808 | 344,116,204 | 1.86 | 168,273,528 |
| core | 末轮 | 6,123,345,444 | 34.07 | 1,499,684,736 | 2,587,641,120 | 17.12 | 975,812,688 |
| core | 重放 | 同末轮 | 33.44 | 同末轮 | 同末轮 | 16.69 | 同末轮 |
| map | 1 | 38,394,610 | 0.22 | 20,479,368 | 37,049,965 | 0.23 | 18,760,320 |
| map | 2 | 210,552,092 | 1.18 | 109,038,384 | 206,759,636 | 1.27 | 101,478,360 |
| map | 3 | 240,312,803 | 1.42 | 124,071,840 | 235,907,577 | 1.38 | 115,494,576 |
| map | 4 | 378,182,782 | 1.93 | 213,863,208 | 318,767,774 | 2.00 | 163,514,952 |
| map | 5 | 380,240,073 | 2.03 | 214,904,280 | 320,769,918 | 1.91 | 164,488,056 |
| map | 6 | 436,620,329 | 2.56 | 241,087,680 | 376,070,182 | 2.13 | 190,348,392 |
| map | 生成器 | 743,785 | 0.00 | 524,784 | 743,785 | 0.00 | 524,784 |
| map | 末轮 | 16,492,141,582 | 100.35 | 3,514,961,952 | 5,061,181,361 | 31.88 | 1,648,871,232 |
| map | 重放 | 同末轮 | 94.94 | 同末轮 | 同末轮 | 33.61 | 同末轮 |
| mixed | 1 | 37,911,606 | 0.26 | 20,282,856 | 36,567,111 | 0.22 | 18,563,856 |
| mixed | 2 | 210,093,091 | 1.35 | 108,851,976 | 206,301,827 | 1.48 | 101,292,048 |
| mixed | 3 | 239,857,400 | 1.36 | 123,887,424 | 235,453,366 | 1.58 | 115,310,256 |
| mixed | 4 | 376,963,988 | 1.93 | 213,144,720 | 317,967,147 | 1.97 | 163,107,504 |
| mixed | 5 | 379,021,298 | 1.77 | 214,185,792 | 319,969,310 | 1.79 | 164,080,608 |
| mixed | 6 | 435,402,425 | 2.50 | 240,369,768 | 375,270,445 | 2.19 | 189,941,520 |
| mixed | 生成器 | 743,785 | 0.00 | 524,784 | 743,785 | 0.01 | 524,784 |
| mixed | 末轮 | 16,187,739,831 | 96.24 | 3,457,817,712 | 4,989,661,222 | 30.48 | 1,630,012,272 |
| mixed | 重放 | 同末轮 | 95.57 | 同末轮 | 同末轮 | 32.23 | 同末轮 |

### 完整验证与缓存复测

在 [PR #6](https://github.com/anreonyr/Verto/pull/6) 的 1b92b36 上，本机先清空构建目录，再连续执行下列命令。

~~~sh
make clean
time make -j2 verify BUILD_JOBS=2 TEST_JOBS=2
time make -j2 ci BUILD_JOBS=2 TEST_JOBS=2
~~~

完整验证用时 363.219 秒，运行全部 43 项 Python 检查。第二次用时 173.212 秒，重新运行 10 项，复用 33 项。两次都从空记录完成三代自举，由第三代重新执行生成器，逐字节复核 12 个目标及其输入，并对照 75 个布局样例和历史摘要。

旧版 89e1340 在本机两次并行重建时都在第三代 `map` 报告 `guest rejected input`。单独重建该目标后，独立复现和摘要检查通过。新版第二次计时与这次补跑有重叠。下表仅比较 GitHub 上成功的作业。

GitHub Actions 使用 Ubuntu 24.04、4 个逻辑 CPU、2 个构建进程和 2 个测试进程。作业时间从第一行日志算到最后一行，包含依赖安装和缓存操作，取整到秒。`make ci` 一列取自作业内的 `time`。每个数字来自一次运行。

| PR 与作业 | 作业秒数 | `make ci` 秒数 | Python 执行 / 复用 |
|---|---:|---:|---:|
| [#5 冷构建](https://github.com/anreonyr/Verto/actions/runs/51164352462) | 471 | 442.131 | 41 / 0 |
| [#5 缓存命中](https://github.com/anreonyr/Verto/actions/runs/51166086550) | 291 | 274.725 | 9 / 32 |
| [#6 冷构建](https://github.com/anreonyr/Verto/actions/runs/51174341085) | 420 | 404.123 | 43 / 0 |

#6 首轮恢复了主干的候选缓存，但没有目标命中，所有 Python 检查都重新执行。从开始 `make ci` 到第一代公开目标构建完成，从 #5 的 151.5 秒降至 103.3 秒。第三代对照在第 265.5 秒完成。并行运行的 Python 测试到第 404.1 秒结束，其中 Addi 编码穷举占用一个测试进程 149.79 秒，Choice 搜索占用另一个进程 118.22 秒。这些时间有重叠。完整作业离约 5 分钟的目标仍差 2 分钟。

[PR #6 的说明](https://github.com/anreonyr/Verto/pull/6)记录该提交的缓存命中数据。两次提交之间只改变文档，工作流按整个 PR 相对主干的差异选择验证范围。

# Verto 的 Form 同一性与显式写回

本文按时间保留各轮的路径和种子摘要。文中的旧命令对应当时的工作树。当前 `make origin` 的信任起点、前缀切换与单串过渡见[完整复现顺序](origin.md)。[配对与名称迁移](#配对与名称迁移)之后的空串变更见[从旧种子重建](empty.md#从旧种子重建)。当前构建见[工程自举与验证](modules.md)。

本次整改以原生语法版的源码和种子为基线。Core 解释器、Core 生成的 RV64I 程序和布局入口都先匹配边界，再约束同一名称所指的 Form。写回由入口最终返回的显式更新决定。

## 从一条规则看变化

~~~verto
Inspect #v middle :: #v #v => (v,middle)
~~~

取 A 为 `(*...)`，B 为 `((*.),(..))`，C 为 `((*.),.,.)`。下面的项数指解构时直接看到的子项数。

| 实参顺序 | 是否匹配 | v | middle 的项数 |
|---|---|---|---:|
| ABC、CBA | 成功 | `(*...)` | 2 |
| ACB、BCA | 成功 | `(*...)` | 3 |
| BAC、CAB | 成功 | `(*...)` | 4 |
| 任意一个参数改成 `(.*..)` | 失败 | 无绑定 | 无绑定 |

递归匹配先划定每次出现的范围。范围内按顺序收集叶子，空串不贡献叶子，单个原子不拆开，物理字段按 Site 递增读位，填充不参与。零个叶子对应 `~`，一个叶子对应原子本身，多个叶子对应一层串。于是 `*` 与 `(*)` 满足同一个 `#v`，但普通模式 `*` 仍不能直接匹配 `(*)`。`19` 与 `(1,9)` 不同，`1` 与 `*` 也不同。

只出现一次的具名投影可以写成 `Form #v => v`。若只出现一次又没有在右侧使用，编译器拒绝该规则。需要修改原位置时应给该次出现命名。直接把共同 Form 当作目标会被拒绝。

## 源码逐项检查

| 原有用途 | 现在怎样表达 | 可查的源码 |
|---|---|---|
| 语法分隔符、嵌套记号、缩进 | 记号按递归模式分解，缩进按层数比较 | `library/reader/Lex.vt`、`library/reader/Group.vt` |
| 原位置与内容共用一个变量 | `Tie` 保存共同名称和本次出现的私有槽。模式保留约束，重建原对象时读私有槽 | `library/reader/Pattern.vt` |
| 同一规则中的多次捕获 | 解释器先取 `Leaves` 并规范化。原生编译器为原对象和规范 Form 生成不同的读取表达式 | `library/Evaluate.vt`、`library/Tree.vt` |
| 原生树比较 | 普通字面量保留精确匹配。重复投影调用 `CompareForm`，按叶子比较并检查两端是否同时结束 | `library/rv64i/Runtime.vt`、`Lower.vt`、`library/LinkImage.vt` |
| 空占位串表示的宽度、位置、对齐量 | `SameLength` 逐项消耗。一个内容为空的槽仍计一次。宽度传播只增加新绑定时，用表长判定稳定 | `library/Exact.vt`、`layout/Bounds.vt`、`Placement.vt`、`Transfers.vt` |
| 布局、指令、事实表和读取来源 | `SameTree` 逐层拆分两侧，到原子才比较 Form。不同来源的值仍有可能相等，需要时生成运行时比较 | `layout/Match.vt`、`Projection.vt`、`Branch.vt`、`Refine.vt` |
| 同一个值的分组和读取位置 | 比较有效位后合并读取来源，优先已知位，再选较小 Site。位置和原布局只由出现名称保留 | `layout/Image.vt`、`Sequence.vt` |
| 矩阵逆、图节点、结果表、审计序号 | 先分两行，再分四个系数。四个名称分别约束各自的 Form | `choice/Algebra.vt`、`Graph.vt`、`Search.vt`、`entry/audit.vt` |
| 由结果的内部类型或形状推断写回 | 显式更新保留目标，只有最终更新进入 `WriteRecord`。移除 `SelectView`、`MemberTree` 和 `SameRecord` 等猜测路径 | `layout/Evaluate.vt`、`Write.vt`、`Branch.vt`、`Transfers.vt`、`Loop.vt` |

保留的 `#` 用于原子、明确的一维串和已分隔字段。典型例子有字节、Bit、标记、十进制字符、同域名称表、私有路径、寄存器编号和单个矩阵系数。Core 的 `Find` 只用于同域键表，用户名称和内部路径由不相交的前缀区分。结构化查询另按字段匹配。原有 `addi/Addi.vt`、`library/Binary32.vt` 和 `program/export/Main.vt` 中这些比较不需要恢复树相等。

### 为什么不能整张矩阵只写一个名称

~~~verto
Both
    ((#a,#b),(#c,#d)) ((#a,#b),(#c,#d)) ((#a,#b),(#c,#d)) q _ _ _ => Hit q
    _ _ _ _ op matrix tail => Undo op matrix tail
~~~

系数使用有符号一元串。单位矩阵与 `((2,0),(0,0))` 都只有两个正号。直接比较整张矩阵的 Form 会丢失两个正号分属哪些系数的信息。独立整数模型枚举 256 组有序 ADD、SUB 操作，识别 10 组互逆操作。按整张矩阵取 Form 多接受的 8 组都被新规则排除，正反方向的 512 次查找也与整数模型相符。

## 何时写回

以下是同一个入口 `F s[16] :: [a[8],b[8]]` 的四种右侧。在小端字节串 `12 34` 上，寄存器中的数值按十六进制书写。

| 右侧 | a0 返回 | 结束后的两个字节 |
|---|---|---|
| `(b,a)` | `0x1234` | `12 34` |
| `Form (b,a)` | `0x1234` | `12 34` |
| `s{a => b,b => a}` | 原基址 | `34 12` |
| `s{s => s}` | 原基址 | `12 34`，零次存储 |

最后一层调用可传回更新目标。嵌套更新作为子表达式时只提供重建的值。例如 `s{b => Change a}` 只向 b 提交结果。原来依赖同形返回触发写入的程序应改用显式更新。四个受影响的样例已经迁移。

有限标量最多返回 64 个有效位，空 Form 返回 0。直接返回 `i8 -1` 和经 Form 返回都得到 255。显式更新仍检查各个目标宽度，并保留未命中位和填充。以真实开放尾部结束的连续区间返回字节指针及位内偏移，有限尾部按值返回。错序、跨缺口的开放拼接被拒绝。

## Form 迁移时的自举记录

这段历史数据对应提交 `61d65d5`。新种子的来源与当前成本见[工程验证](modules.md)。

构建只需要一份已经能编译当前语法的 `seed/core.elf`。引入这份种子时，用上一版原生语法编译器编译当时的 Core，再用所得程序重编相同的源码。下表保留该次迁移的来源摘要。当时的自举直接使用该种子，连续编译三代，四份 ELF 均为 804,248 字节。

| 对象 | SHA-256 |
|---|---|
| 上一版种子 | `26c3f4336a7619d5da8149197b4d1ba40407f3e653f4cedb17f096c60b653487` |
| 本次拼接后的 Core 源码 | `27df634570202ac7f7f92bf27fb2ba94bf9b9ce2005714e9972edc296136333d` |
| 过渡编译器 | `c1ed61205ca129c4ac10ac6ec5f4b062ebe2c7f6712dffeb0022ebae5e6de3a4` |
| 复现的种子、本版种子及三代结果 | `9dac9cbf0c030e98a3de9afa88d1f1b083936754d91a76b3f3e2e4c4e5affb8b` |

原生比较器借用当前堆顶后的空闲区暂存一侧的叶子，在另一侧遍历时逐项比较，返回时恢复调用者的栈。读取共同名称时才构造规范串。暂存空间随一侧叶子数增长，遍历栈随递归深度增长。原生编译器文件由 711,936 字节增至 804,248 字节。两版各编译自身时，运行器记录的指令步数由约 22.54 亿增至 35.70 亿。两次源码量不同，该数字反映整次自举成本。

## Form 迁移时的验证记录


| 项目 | 实测结果 |
|---|---|
| Core 解释与原生执行 | 同一批 281 项期望全部符合，另有 4 个无效绑定被拒绝。最长输入 65,536 字节的嵌套、末项不等和投影回读通过 |
| 两个入口共用同一组规则 | 34 项，包括六种排列、空串、单个 Bit、原子与 ASCII |
| 布局三次约束 | 84 份程序，21,504 次执行，错误为 0。四种布局下的六种排列占其中 6,144 次 |
| 位置与共同 Form | 644,306 次执行，包含六种参数排列下的解构、原地址和带填充写回 |
| 访存粒度 | 1 至 64 位宽度，遍历字节内起点。1,612 次编译，469,526 次执行 |
| 组合与写回 | 538,923 次执行，包括跨字节字段、纯返回、显式目标、嵌套更新以及填充保护 |
| Addi | 两种路径各 5,088 项对照 LLVM。另有 20 条逐条执行检查 |
| 表征选择 | 256 组有序操作、512 次矩阵查询、1,089 种有序切换，分别移除 ADD 和 SUB 后重验 |

各行对应不同测试脚本，不将相互重复的子集累加为总量。测试在 Linux 下运行，Core ELF 用项目的 RV64I 运行器执行，布局机器码用 Unicorn 2.1.4 执行，部分编码另与 LLVM 19 对照。没有使用 RISC-V 实机。

第三代重建了位置示例、库导出器、Addi、操作提取器、搜索与审计入口和两个布局工具，并逐字节重放 75 个布局样例。和上版比较，74 个样例的目标码完全相同。`SplitCommon.bin` 从 36 字节减到 32 字节，命中时直接向 a0 装入 4，省去了从临时寄存器复制的步骤。新旧两版分别执行全部 256 个输入，低四位为 1 时返回 4，其余返回 0，均无存储。64 项历史基线只更新了这一项。

## 复现

进入仓库根目录。需要小端 64 位 Linux、GNU Make、C11 编译器、Python 3、Unicorn 和可加载的 libLLVM-19.so。运行器预留 8 GiB 虚拟地址空间，内存有限时可去掉并行参数。

~~~sh
make clean
make -j2 verify
sha256sum --quiet -c test/proof/generations.sha256
sha256sum --quiet -c test/proof/inputs.sha256
sha256sum --quiet -c test/proof/targets.sha256
sha256sum --quiet -c test/proof/programs.sha256
~~~

完整验证输出到标准输出和标准错误。可用 `make -j2 verify >verify.log 2>&1` 在本地保存日志。

## 早期 Form 迁移的适用范围

当时统一的是具名 `#v` 的含义。Core 处理已构成的串，布局入口还要处理符号读取、位宽、物理位置和写回计划。布局特有的 `@p`、`$n`、`Layout(c)` 和匿名投影 `#_` 没有扩展为 Core 语法。普通 Core 程序仍以字节串为输出。规则选择可以改变测试顺序和机器码成本，成功时的共同 Form 与参数排列无关。

## 匹配、空间与表征的联合验证

[PR #6](https://github.com/anreonyr/Verto/pull/6) 从 89e1340 的 [SplitCommon.vt](../source/Language/Layout/test/examples/SplitCommon.vt) 出发。A 表示 `((*.),(..))`，B 表示 `(*...)`，X 表示在位 0 开始的四位字段。每列都是已独立划定的一个实参。F 为 `(*...)`，Q 为从 X 读取的四位。表中的比较表示逻辑条件，生成器可以合并相邻位的判断。

| 参数顺序 | 第一次绑定 | 第二次比较 | 第三次比较 | 中间实参 a |
|---|---|---|---|---|
| A B X | F | F 与 F | F 与 Q | 四项，无址 |
| A X B | F | F 与 Q | F 与 F | X，保留起点 0 |
| B A X | F | F 与 F | F 与 Q | 两组，无址 |
| B X A | F | F 与 Q | F 与 F | X，保留起点 0 |
| X A B | Q | Q 与 F | F 与 F | 两组，无址 |
| X B A | Q | Q 与 F | F 与 F | 四项，无址 |

[公共规则](../source/Language/Evaluator/source/Match.vt)按 P 拆分，头部匹配成功才继续尾部。首次绑定进入本次分支的表。失败时下一条规则取得新表。原对象另有名字时，在投影前保留。在 [1d7ed00](https://github.com/anreonyr/Verto/tree/1d7ed00) 中，Core 用 `Tie` 记录出现位置，布局用 `Slice` 保留尚未读取的位。后续替换见下节。未决结果 `Ask` 直接经过 `MatchRest` 交给分支生成器。验证成功后，`JoinBits` 优先选常量，所以 Q 与 F 匹配后只需继续比较 F。

三种最小差异分别是 `*` 和 `(*)` 的普通模式能区分分组、`#v` 匹配 `19` 时保留整个数字原子、四位输入字段与常量比较时必须等实际字节到达。布局能取到字段的物理位置，Core 只有收到[显式描述](syntax.md#core-中显式提供空间)才能观察它。对位置和布局的重复约束比较完整结构，不能把布局的子项分界抹平。

[Core 测试](../test/test_form.py)用三个不同分组穷举 16 个低半字节及六种顺序，由解释器和原生编译器分别输出数字和字节。[布局测试](../source/Language/Layout/test/test_composition.py)重划为 2+2，六种顺序各跑 256 个字节。每种有 16 个输入返回 4，其余返回 0。写入钩子另查零次存储。标签版本还检查中间实参是否有址。九位更新覆盖全部 65,536 个输入，保留掩码以外的七位。[共同反例](../test/test_space.py)让两个入口执行相同的比较规则，覆盖同址不同长、等长不同布局、相同内容不同位置、填充与匿名有效位。

### 种子和产物

`python3 -B test/origin.py` 从 ba39d20 的种子完成历史过渡并与本轮种子逐字节比较。旧的三代摘要为 `e22fad60516ccf8108e3aa94c8ee57294091348286dd1c6a547823a93940e2c6`，新值为 `69da7cf1e56fa0ca8c6470c160a209ce199c6b3561178d342b92128b62a7a26f`。种子从 1,023,016 增至 1,073,936 字节，包含显式投影的读取、原生比较、共用匹配和名称索引。

下表摘要只列前十位。完整值可对照 [89e1340](https://github.com/anreonyr/Verto/blob/89e1340/test/proof/targets.sha256) 和[PR #6 的记录](https://github.com/anreonyr/Verto/blob/1d7ed00/test/proof/targets.sha256)。reverse、position、link 未变。Reader 进入 addi、lift 和 Choice，解释器包含新匹配规则，Layout 的 map 和 mixed 都组装相同的公共片段。Choice 四个目标包含同一套搜索规则。生成的指令目录以及历史样例摘要保持原样。

| 目标 | 旧 | 新 |
|---|---|---|
| addi | `a092a5bb82` | `d85d5ebfdc` |
| audit | `29ccf9b39e` | `2cceceb508` |
| final | `39e3a8ee7a` | `64434ca9fd` |
| lift | `31d2b6c7c2` | `1fe78ac6aa` |
| pairs | `c62c55d449` | `5e050c57de` |
| search | `5d2e0631cd` | `d7eaa5cff4` |
| core | `e22fad6051` | `69da7cf1e5` |
| map | `9e6dedffab` | `07192419d1` |
| mixed | `52c9641000` | `deedb6a247` |
| interpret | `f2327ce494` | `b96991817f` |

## 来源、划分与同时替换

本轮基线为 [1d7ed00](https://github.com/anreonyr/Verto/commit/1d7ed00d586ec541a81e89cf2ff165f07a955d9e)。在 [Selector.vt](../source/Language/Layout/source/Matching/Selector.vt) 中，切点决定右侧引用哪些原变量。物理输入上的恒等代入直接留下右侧。重划提取过的内容时，将实参交给 [Match.vt](../source/Language/Evaluator/source/Match.vt) 与 [Apply.vt](../source/Language/Evaluator/source/Apply.vt)。生成的规则可以脱离布局入口求值。

### 怎样区分相同内容的不同来源

| 检查 | 判据 |
|---|---|
| [生成的规则](../test/test_selector.py) | 递归检查模式和结果只含空串、变量、配对。在 Core 中直接执行五条规则，覆盖填充、匿名有效位、全填充组、嵌套组和非零起点的固定乘积。 |
| [投影与重建](../test/test_space.py) | 位置、跨度与布局均能解构。重建外层串时，保留原来的三项实参。相同叶序但递归分组不同的布局不相等。数字常量按拼写匹配，`@(_,3)` 和 `$(9,_,_)` 分别检查位置与跨度。 |
| [同一批辅助规则](../test/test_context.py) | 解释执行和原生 Core 对照 131 项期望。布局端用真实位置或构造串执行对应规则，检查返回结果与零次写入。 |
| [原串与重划](../source/Language/Layout/test/test_substitution.py) | 逻辑起点 1 与提取后的起点 0 对两位对齐给出不同结果。重划原串仍可读取填充。全填充的物理组可自更新，纯构造的全填充组与空串不能成为写回目标。 |
| [共同内容](../source/Language/Compiler/test/test_projection.py) | 检查重复变量、分支回退、保留原分组，以及一项余串与单叶的区别。 |

### 四个位上的全部有序选择

[selections](../source/Language/Layout/test/test_substitution.py) 把低四位作为原绑定，从高四位取得替换值。长度 0 到 4 共有 341 个有序选择。对长度 n 的每种选择，穷举 16 个原值及全部 2ⁿ 种新值。读取允许重复，校验 74,896 次结果并检查零次存储。空选择只做读取。64 种非空且互不重复的选择产生 10,112 次更新，逐次核对返回基址、整个输入和两侧保护区。另有 276 种选择含重复目标，在生成机器码之前全部拒绝。

同一组显式写回即使两个新值相同，或一个更新会被优化为自复制，也要在消除自复制之前检查物理范围。开放尾部有起点但无已知终点，两个尾部必定相交。正好在尾部起点结束的前缀可以与它并列，判定无需读取尾部。只读重用和子表达式中的纯替换没有这个限制。上述验证针对替换后的结果，不保证处理器上多条存储指令具有原子性。

### 复核种子

下列命令是本节所述旧前缀版本的历史记录。#6 种子无法直接读取新前缀，复核当前版本请按[历史过渡](modules.md#从改造前的编译器复核种子)运行。

~~~sh
make build/run build/supply
git show 1d7ed00:tool/seed.elf >build/pr6.elf
sh tool/build.sh build/pr6.elf core build/transition fresh
sh tool/build.sh build/transition.elf core build/rebuilt fresh
cmp build/transition.src build/rebuilt.src
cmp build/transition.elf build/rebuilt.elf
cmp build/rebuilt.elf tool/seed.elf
python3 -B test/origin.py
~~~

在 [8c404ae](https://github.com/anreonyr/Verto/commit/8c404aee166c2337b629223cb1b7480defc0c63b) 中，种子由 1,073,936 字节增至 1,090,528 字节。种子和三代 ELF 的 SHA-256 均为 `3f77728664975ef07db10047b2abbe765beb68346330cfe3edd210baa92b4e55`。三代输入均为 73,711 字节，SHA-256 为 `2cc952ca12abe7102cc13120ed92634e79bb5bee1e98a830bbfa5308ce86420b`。

[产物清单](../test/proof/targets.sha256) 中，core、interpret 组装了新的读取与求值规则，map、mixed 组装了布局编译器和共用规则。addi、lift、audit、final、pairs、search 也依赖 Reader。reverse、position、link 的 ELF 不变。[输入清单](../test/proof/inputs.sha256) 只更新 core、mixed、audit 的输入和 Layout 的工程声明。指令目录、75 个布局样例的机器码和其中 64 项历史基线均沿用原记录。

~~~sh
make clean
make -j2 verify BUILD_JOBS=3 TEST_JOBS=3
for file in test/proof/*.sha256; do sha256sum --quiet -c "$file" || exit 1; done
~~~

8c404ae 清空构建目录后全量验证用时 342.136 秒。47 个 Python 检查均实际执行，未跳过或复用。第三代独立生成 12 个公开目标及其输入，复现全部 75 个布局样例。五份清单共 169 条摘要全部通过。替换专项检查共编译 453 份成功程序，在 Unicorn 中执行 97,043 次，另有 292 份程序按预期被拒绝。运行使用 Linux x86-64、仓库 RV64I 运行器、Unicorn 2.1.4 和 LLVM 19。

## 完整 Cell 与子模式

[Core 读取器](../source/Language/Reader/source/Pattern.vt)和[布局读取器](../source/Language/Layout/source/Reading/Pattern.vt)都将 `$c` 解释为完整 Cell。旧模式 `Layout(c)` 已移除。旧程序的 `$n $n` 仍能编译，但会比较完整的三项串。只要求等宽时应写 `$(n, _, _) $(n, _, _)`。可对照[迁移说明](syntax.md#匹配投影结果)和[库规则](../source/Language/Layout/source/Library/ProjectFields.vt)。

[空间测试](../test/test_space.py)把同样的约束交给 Core 解释器、原生 Core 和布局入口。下面各例中，每一对字段都等宽且有效内容相同。

| 改变的条件 | `$c $c` | `$(n, _, _) $(n, _, _)` |
|---|---|---|
| 只改变位置 | 成功 | 成功 |
| 对齐要求从 2 改成 1 | 失败 | 成功 |
| 第一个位另有一层分组 | 失败 | 成功 |

同一 Cell 内的 `$(n, n, _)` 比较宽度和对齐。不同实参上的 `$c $(c, _, _)` 把完整三项串与一个宽度原子交给同一套绑定规则，比较失败后继续下一分支。旧投影放在左侧会被拒绝，右侧仍能调用用户定义的普通规则 `Layout`。

[Core 分组](../source/Language/Reader/source/Group.vt)对 `@`、`$`、`#` 共用前缀处理。例子 `Tail ((_) $c) => Width c` 跳过首项，再从余串取得 Cell。纵向列表中，投影与它的参数共占一项，放在首行或末行都与逗号写法一致。

### 自举与复现

按上节命令从 #6 合并点过渡，再把起点换成 `8c404ae` 重做一次。两次得到的编译器均能逐字节复现自身。修正余串和纵向分组后，种子从 1,090,528 字节减至 1,083,632 字节。第三条路径通过 `python3 -B test/origin.py` 从 `ba39d20` 独立重建。

| 对象 | 字节数 | SHA-256 |
|---|---:|---|
| 种子及三代 ELF | 1,083,632 | `3da4cdb509d505286cc02b42a2ce671729db542efc0431e096b6bbb56b6b2d41` |
| 三代输入记录 | 73,357 | `220944b1c56f399a52e29633ad28abbc5db2cef37dbc5a7f7356fd5726ccbd3c` |

另以 8c404ae 的布局编译器为对照，在 `s[64] :: [x[w a], y[w 1]@32]` 中将 w 逐一换成 1 至 16，a 分别换成 1、2、4、8。每组检查两种取宽度写法、两种取对齐写法、两种完整比较写法和一种等宽比较写法。对应的 448 份新程序与旧语义下的等价程序生成相同机器码。每份运行三个输入，共 1,344 次，均返回预期结果且没有写入。

清空构建目录后，`make -j2 verify BUILD_JOBS=4 TEST_JOBS=5` 用时 211.964 秒。47 个 Python 检查全部执行，第三代独立复现 12 个公开目标及对应输入和 75 个布局样例。五份清单的 169 条摘要均通过。与 8c404ae 相比，75 个样例、其中 64 项历史基线和指令目录的机器码保持不变。

## 配对与名称迁移

| 阶段 | 种子 SHA-256 | 改动来源 |
|---|---|---|
| R0 | `3da4cdb509d505286cc02b42a2ce671729db542efc0431e096b6bbb56b6b2d41` | 起始版本，只增加对照测试 |
| R1–R3 | `854bc1bf48c782359898e553d3da5323e09d0208b71ce1e8fe54185ae8a18a6a` | Core 读取器接受带显式右子树的配对。空间投影和自描述库独立于种子 |
| R4 | `e8f58ec3669141df5a16edb2f74a1b7b7f29c540f5ec0ac1f1e8d7c9c96b6e49` | 共用词法、分叉和身份解析，迁移前缀，装配器直接公开绑定并检查路径分段。种子由 1,087,216 字节变为 1,113,784 字节 |

同一份源码在分叉中展开多次时，Core 和 Layout 都通过 [Identity](../source/Language/Reader/source/Identity.vt) 在 [Paths](../source/Language/Reader/source/Paths.vt) 展开前记录出现路径。旧的 Layout 在展开后给每条规则重新编号，因而将同一处声明误判为两处。布局只在计算字段约束时取回拼写，解析身份时保留出现路径。[共用对照](../test/test_prefixes.py) 覆盖同一前缀的两条分支、独立重名、内层遮蔽、前向引用、裸名捕获和非法前缀。

源码输入、各可执行目标与三代种子分别记录在 [inputs](../test/proof/inputs.sha256)、[targets](../test/proof/targets.sha256) 和 [generations](../test/proof/generations.sha256)。历史样例机器码及搜索表仍使用原有对照。复核过程见[从平铺工程重建种子](modules.md#从改造前的编译器复核种子)。

### R5 的对读验证

[三字节示例](reading.md)将每一处省略和补全交给编译器验证。Sequence、Exact、Table、Evaluator 和 Assembly 中的首尾分解换用单冒号。只做这些改写时，种子、第一代编译器和 12 个公开目标与 R4 逐字节相同。

行尾分发 `?` 时，`Present #ticket` 占两项。R4 已让两个入口共享分叉展开和身份解析。[分叉测试](../test/test_shared_reader.py)对照隐式分项、显式逗号和单冒号右子树。[阅读测试](../test/test_reading.py)从使用方核对原式与展开式的行为。R5 只更新发生变化的源码输入记录。

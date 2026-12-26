# Verto TODO

第 1、2 项以 [PR #6](https://github.com/anreonyr/Verto/pull/6) 合入后的 `1d7ed00` 为基线，合并处理匹配、划分和替换。第 3、4 项保留原验收范围。此前以 `89e1340` 为基线的工作详见[六种排列与对照记录](verification.md#匹配空间与表征的联合验证)、[空间输入](syntax.md#core-中显式提供空间)、[交换](../source/RV64I/Choice/README.md#7交换与平移的组合)与[性能测量](modules.md#自举成本)。

## 1、2. 将布局声明编成普通串的绑定与替换

```verto
Read s[8] :: [x[4]] => Use ((*.), (..)) x (*...)
Use
    #v #v #v => Swap v
    _ _ _ => .
Swap [lo[2], hi[2]] => (hi, lo)
```

- [x] 跟踪三个实参的六种排列。由[共用的 Match](../source/Language/Evaluator/source/Match.vt) 保留每次命中的原绑定并匹配投影结果。[布局入口](../source/Language/Layout/source/Matching/Projection.vt) 将尚未确定的位比较交给运行时分支。
- [x] 共用分解、绑定和匹配失败处理。[Select](../source/Language/Evaluator/source/Select.vt) 按源序选择规则，[Apply](../source/Language/Evaluator/source/Apply.vt) 处理空串、原子、变量、配对和递归调用。[布局求值](../source/Language/Layout/source/Matching/Evaluate.vt) 在共享规则之前处理待决分支和写回。
- [x] 将 `Use` 的共同约束分别交给 Core 解释器、[原生执行器](../source/Language/Compiler/source/Machine/Runtime.vt)和布局入口。用各自的输出规则验证 `v` 可按 2+2 重新划分，`a :: #v` 中的 `a` 保留本次命中的结构和已有位置。确认布局入口只有最终的显式更新写回。

**验收**　六种排列得到相同的共同 Form。上例对全部 256 个输入字节，低四位为 1 时返回 4，其余返回 0，均不写内存。另用 `*` 和 `(*)` 检查普通模式仍能区分分组。

### 从切点到最终写回

- [x] 对照 [Core 的展开规则](../source/Language/Reader/source/Pattern.vt)和[布局的投影规则](../source/Language/Layout/document/projection.md)，逐项推导 `@p`、`$c`、`#v` 在 Core 中需要哪些输入。分别检查纯构造串、连续字段和不连续拼接，说明信息缺失时哪一步匹配失败。
- [x] [Selector](../source/Language/Layout/source/Matching/Selector.vt) 将切点编成只含空串、变量与配对的规则。[独立检查](../test/test_selector.py) 把规则交给 Core 求值。[Substitute](../source/Language/Layout/source/Matching/Substitute.vt) 保留重划分所需的原实参和对齐要求。
- [x] 用普通串描述已有的基址、位偏移、跨度、对齐与子项。`@(_, p)`、`$(n, _, _)`、`#(x, y)` 可继续解构对应的结果。只比较跨度时在两个 Cell 的首项绑定同名变量。
- [x] [最终写回](../source/Language/Layout/test/test_substitution.py) 校验原绑定。允许重复读取与嵌套构造，拒绝没有写入来源或物理范围相交的显式目标。
- [x] 在两个入口复用同一组反例，覆盖同址不同长、等长不同布局、相同 Form 位于不同位置，以及填充位与匿名有效位的区别。

**验收**　[跨字节的九位字段](../source/Language/Layout/test/examples/NineWrite.vt) 起点为 3，跨度为 9，替换后其余 7 位保持不变。`[a[3],5,b[8]]` 的跨度为 16，Form 长度为 11。取共同 Form 不凭空产生可写位置。

## 3. 扩大可自动选择表征的替换范围

[基线搜索器](../source/RV64I/Choice/README.md) 处理 x5、x6 上的常量平移，用最多两步 ADD、SUB 构造候选表征，按实际指令数计费。

- [x] 先选一个超出平移范围的最小例子，例如交换两个寄存器。写明哪些中间状态必须可观察，给出直接实现作为成本基线。
- [x] 从[机器规则](../source/Language/Compiler/source/Machine/ISA.vt)推导可逆的 E 和候选 G。逐个证明可解码且满足 `E(F(x)) = G(E(x))`，保留无法证明的反例。没有合格候选时使用直接实现。
- [x] 对照[独立搜索与执行检查](../source/RV64I/Choice/test/test_search.py)，计入进入、切换和退出表征的指令。分别检验逐步可观察和仅观察最终结果的程序。

**验收**　在声明的候选集合和搜索预算内，结果与独立最短路一致。检查回绕、未参与运算的寄存器和最终 PC，记录最短指令数及对应机器码。

## 4. 降低 RV64I 执行器与编译器的自举成本

[PR #5](https://github.com/anreonyr/Verto/pull/5) 的 GitHub 作业实测为[冷构建 7 分 51 秒](https://github.com/anreonyr/Verto/actions/runs/51164352462)、[缓存命中 4 分 51 秒](https://github.com/anreonyr/Verto/actions/runs/51166086550)。后者的第一代公开目标全部命中，三代编译器仍耗时约 101 秒，第三代独立重建与对照约 174 秒。

- [x] 用 `core`、`map`、`mixed` 分别测量完整构建和末轮输入重放。记录每轮请求的指令数、CPU 时间和堆用量，区分重复求值、生成器执行和最终编译的成本。
- [x] 固定 ELF 和输入，分析[运行器](../tool/run.c)的取指、译码、访存与跳转开销。逐项比较每百万条客体指令的耗时，核对输出、退出状态、指令计数和非法操作拒绝行为。
- [x] 固定运行器，从[工程请求](../source/Language/Assembly/source/Visit.vt)追到[编译入口](../source/Language/Compiler/source/Main.vt)，找出重复解析、匹配和构造的具体调用。逐项验证哪些替换可以省去，并比较总指令数和堆用量。

**验收**　在相同资源和并发度下分别复测冷构建与缓存命中，目标为完整冷验证约 5 分钟、缓存命中的 PR 验证 1～3 分钟。保留三代从空记录自举、第三代独立执行生成器、输入与 ELF 逐字节对照、全部样例和历史摘要检查。完整验证必须运行全部 Python 测试。

## 回归验证

| 改动范围 | 先运行 |
|---|---|
| 匹配与投影 | `make test-core test-native && make test SCOPE=Language/Layout` |
| 表征与指令选择 | `make test SCOPE=RV64I` |
| 执行器与自举性能 | `make selfhost && make test-core test-native` |

完成每项整改后运行 `make clean && make -j2 verify`，核对三代自举、工具与样例重建结果。若种子或参考机器码改变，在[验证记录](verification.md)中说明原因并附上新旧结果对照。

## 从子串到自描述

[追踪项 #16](https://github.com/anreonyr/Verto/issues/16) 的六步对照可从[同一份输入](reading.md)复验。R0 固定输入、切点和反例。R1 给配对保留右子树。R2 检验子串的物理来源与写回。R3 检查整棵树、内容和计入自身的长度。R4 从名称追到声明。R5 复核简写、展开、实例和真实指令。

已保留的边界见[声明与编码](bindings.md)、[位置与约束](../source/Language/Layout/document/intervals.md)和[多解的长度](../source/Library/Structure/Extent.md)。若要进一步改变这些选择，先指出哪些已有匹配结果允许变化。

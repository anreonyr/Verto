# Verto v2 r5 工作记录

原件见 HANDOFF.sha256、baseline/、work/、tree/、evidence/。开发副本 release/，中间产物 build/。以下是实施前的验收对应表。只有实测通过才移入通过项。

| 任务书 | 实现位置（计划） | 独立检查 |
|---|---|---|
| §2 固定 Core、四标签、32 字节布局、直接 ELF | release/Verto.vt，保留 Rewrite 原字节与调用路径 | 基准块计数、执行路径、回归与自举 |
| §3 §7 单树、字面量、作用域、局部匹配、Name | §3 前端 | accept/structures.py、tree_shapes.py、legacy_suite.py，补作用域与错误测试 |
| §3 §8 逻辑 Cell、任意 Site、保形 Form、重复与延迟 | §3 展开、§5 依赖 | accept/relations.py、两份 positions.py、故障探针与递归 |
| §3 公共模板、局部与联合更新、绑定的接收者 | §3 前端 | 两种 Maze 各 1060 次、三种交换、非法形式 |
| 提案 §9 机器入口、Name 到 Site、映射和权限 | §5、§6 普通规则 | 原始 Swap、变换目标、未映射/只读/地址与范围 |
| 提案 §10 指令选择、存活、并行更新、快照 | §5、§6 普通规则 | machine_cases.py 19 种、固定与新随机、改变布局、真实寄存器内存、代码及读写轨迹 |
| §5 冲突、别名、重叠与拒绝 | §6 目标约束及有诊断的失败 | 静态与动态正反例、反序、同址 |
| §5 兼容、诊断、自举与成本 | 显式 v1 入口、v15 → Bridge → work → tree → release | 严格 compat、引导三代哈希、独立客体、分项测量 |
| §6 交付 | 源码与 ELF、说明与一键验证、日志 | 干净目录重新构建、复验、归档读取 |

## 起点
已读 TASK.md、START.md、Proposal.txt。运行 `sha256sum --quiet -c HANDOFF.sha256` 与 `(cd baseline && sha256sum --quiet -c SHA256SUMS)` 均通过。已复制 tree/。下一步 `sh rules/test.sh`，然后用 tree/Verto.elf 编译 targets/ 的五个文件。

## 第一阶段 · 任意位置与逻辑投影

- `sh rules/test.sh` 通过。原编译器对 targets/{Copy,Indirect,Positions,Swap,Maze}.vt 均返回 1、输出 0 字节，见 logs/r3-*.log。
- `./guest tree/Verto.elf < release/Verto.vt > build/B.elf`，用新 ELF 再编自身，比较一致。入口 Build 实际经 Settle 解出两个载荷。新增位置是私有 Name 加普通 Pair，位置和内容均可任意分叉。只为新式 # 添加区分 Cell 与普通树的延迟投影。旧版三元投影仍在显式兼容路径。
- `python3 accept/relations.py ./guest release/Verto.elf`、`python3 accept/positions.py ./guest release/Verto.elf targets/Positions.vt`、`python3 accept/structures.py ./guest release/Verto.elf` 通过，见 logs/first-cell.log。另跑了 `sh rules/test.sh release/Verto.elf`、tree_shapes.py 和 examples/Cells.vt 正反探针。
- 下一失败项 `./guest release/Verto.elf <targets/Swap.vt >build/swap.elf`。继续实现公共结构与机器入口。恢复时先按最新记录核对实际源码和 ELF。

## 第二阶段 · 模板和管道

- 旧实测失败记录。将多行 `->` 误当兄弟候选时 examples/Methods.vt 在输入 AB 时得到 BA，模板 Maze 对 SE 失败。现于缩进分组之前合并管道，得 BD、R。公共模板在读取应用之前收集，并只在方法入口和提供端按同一约定封装接收者。
- 从 tree/Verto.elf 编译本阶段源文件。执行 `python3 accept/maze.py ./guest release/Verto.elf tree/Maze.vt` 及 `python3 accept/maze.py ./guest release/Verto.elf targets/Maze.vt`，原始两版各通过 1060 个完整字节对比。Swap 目前编成流式客体，仍需平台入口及真实副作用。严格兼容测试有两处失败 marker 待解决。
- 下条命令 `./guest release/Verto.elf <targets/Swap.vt >build/swap.elf`，用独立观察器检查物理 x5、x6 及保留值。

## 第三阶段 · 第一条真实交换

- 保留统一 Compile → 规则。用 Execute 在符号化的入站 Cell 上求值；由目标规则解释 Site 和旧值版本。当前实现寄存器复制、置换中破环、活跃值保护、位置到名称的出口观察。状态入口和流入口共用 RV64I 编码器与 ELF 布局。
- `./guest release/Verto.elf <targets/Swap.vt >build/swap.elf`；`python3 tools/rvstate.py build/swap.elf examples/state.json --trace` 执行 10 条至 exit。accept/Raw.c 独立执行去掉最后 ECALL 的指令段，128 次随机状态全部通过。examples/Remap.vt 将任意树映射到 x9/x12，活跃 x7 令临时选择 x13；只提供活跃 x7 时无 ELF，诊断模式 E05。
- 接下来用 19 类实际机器程序测试。首先缺少 `Location` 返回 ['M',0,8] 时的普通内存源和立即数。

## 第四阶段 · 静态访问、跨版本、19 类状态

- 新增 examples/machine/ 的独立源程序（交换内容直接用 targets/Swap.vt）。寄存器阶段仅通过 4 类，见 logs/register-stage-probes.log。指令选择扩充到 1/2/4/8 字节访问、任意 64 位常数、加法、旧版本缓存及提交前重叠检查。静态阶段 18/19，未通过 snapshot，E08。
- 添加跨阶段保存时发现 r3 链接器非字节符号只分配一页。上一版已用 255 个符号，超限后编译被拒绝。bridge/Pages.vt 在 tree/Verto.vt 基础上让非字节原子身份按需使用第 1 至 255 页，保留 0 页及所有旧地址，并用固定 Core 接通入口。用 `./guest tree/Verto.elf <bridge/Pages.vt >build/pages.elf` 再用它重编 tree/Verto.vt 与原 ELF 完全相同。此后初次构建用 build/pages.elf 读 release/Verto.vt。
- `python3 tests/machine.py ./guest release/Verto.elf --rounds 32 --report logs/machine-first.json` 实测 19/19，固定 42 与新种子。静态冲突均为 E04、1、0 字节。snapshot 依次 LD 0、SD 0、LD 0、SD 8，再读旧值回 x5。另需动态地址和动态冲突。examples/Pointer.vt 和 Dynamic.vt 当前未通过。

## 第五阶段 · 动态地址与兼容诊断

- examples/Pointer.vt 保存旧地址，在 x9 被新地址覆盖后，才分别经旧值及新值读两次普通内存。examples/Dynamic.vt 检查指针相同、偏移 4、分离、越界和失配。动态冲突退出 2，非法地址退出 3，当前批次在任何写入之前拒绝。
- 复核发现旧 marker 路径有时读到堆指针的一部分或链接符号序号。空替换体、空局部候选主体及名称行非法 CR 改由语法失败点给出稳定的兼容错误编号。对比脚本与观测器均未改。执行 `python3 accept/compat.py ./guest release/Verto.elf` 101 成功镜像、46 拒绝完全相同；`python3 accept/legacy_suite.py ./guest release/Verto.elf` 174、128、3、7 全通过。新 ELF 首次重编自身逐字节一致。
- 下一项扩展 v2 作用域与结构诊断，尤其 `Read !Apple` 与模式 `?Apple`。同时补全随机动态访问、端点、故障、自举链和清洁目录的验证。

## 第六阶段 · 名称、调用、词法和负对照

- 先复现 `Read !Apple` 将声明收进错误的组、替换体 `?Apple` 被拒绝的情况。为显式引用和单树应用保留独立中间结构，接收者方法与同字变量可分别解析。v2 词法仅在字符串、字符和注释外区分操作符。Cell 第二字段可为应用。
- `python3 tests/frontend.py ./guest release/Verto.elf` 38 源、79 次执行、40 对带成功对照的拒绝全部通过。新 ELF 自编逐字节一致，`accept/compat.py` 保持 101 成功与 46 拒绝。下一项增加联合更新的自持要求与同址写入冲突探针。恢复可先运行 `python3 tests/machine.py ./guest release/Verto.elf --rounds 32`。

## 第七阶段 · 自持关系和冲突

- `logs/self-demand-before.log` 中 `[x, x { # => 36 }]` 以任意次序同时保留和改变同一位置，错误地只做了写入。消除恒等赋值时现在核对其余要求，并为可能相交的位置保留一致性检查。只读寄存器可原样通过，但禁止改写。数值与位串先验证再编码，溢出或畸形输入能产生明确错误。
- 同一组输入在 `logs/self-demand-after.log` 中两种顺序均以 2 退出，原始寄存器与内存保持不变。再次用 `python3 tests/machine.py ./guest release/Verto.elf` 通过 19 类、612 次执行。下一项是跨全部宽度与访存边界的补充测试，并检查运行时未知内容是否会错误地只按符号表达式比较。

## 第八阶段 · 实际输入上的选择

- `examples/Compare.vt` 在修复前对相同寄存器内容给出不等分支。现在仅在机器专用观察器中给未观察的入站内容保留 Port。重复变量逐子树判等。未知比较被需求时，按相同的 Search 和 Substitute 重放已知事实并编出两个分支。已确定物理别名无需读取。修复状态 ELF 对分支标签计入指令数的错误。
- `logs/runtime-equality-{before,after}.log` 显示同一镜像分别取两条路径。执行 `python3 tests/state_cases.py ./guest release/Verto.elf --rounds 32` 通过 250 源、3292 次运行、83 有诊断拒绝，详见 logs/state-specialization.log。19 类原始向量 1156 次实际运行和前端补充测试重跑通过。发行 ELF 重编自身完全一致。
- 下一项：通过原有 Symbols 与 Allocation 检查工具在固定 Core 的实际指令地址和各代内存分配上取证。再跑独立解释器的正反微程序、历史和最终全量验证。

## 第九阶段 · 重建、分配计数、Core 访问与执行器

- `sh release/rebuild.sh build/testchain` 从 v15 重建所有中间镜像，work、tree、交叉复编 tree 与各原件相同，三个发行代逐字节相同。执行 `python3 tools/measure.py build/testchain --report build/replay.json --raw build/replay-data` 复测每代。原版 Allocation.c 与常规执行逐字节、逐指令一致。小型程序 Methods 返回的两个结果节点中一个在堆外，单独的样例运行观察器补记非堆 Print,Write 地址并保持输出总量校验。编译器构建与程序编译仍使用原件。三个发行代各自编译、运行九个程序，记录完全一致。
- `python3 tools/core.py ./guest build/core --report build/core.json --symbols build/core.tsv` 实测 Copy、Swap 和自编译各经过六条 Core 规则入口。用原链接探针与独立 PC 计数器复核，v2 Copy、Swap、Positions、Cells 在三条旧式投影规则均零访问，正对照 tests/legacy-parts.vt 分别为 1、1、3。
- `python3 tests/rvstate_test.py ./guest release/Verto.elf` 固定词与非法输入 10 正 18 反，8 个真实镜像去掉结束系统调用后与原始 Raw.c 做 512 次全寄存器及全内存差分。下一项检查完整历史深度样例及更多观察顺序和布局反例。最终构建仍需从干净目录复验。

## 第十阶段 · 兼容深度与资源边界

- `python3 baseline/check/Verify.py --tests --jobs 2` 完整通过。独立用 `python3 tests/history.py ./guest release/Verto.elf` 与 v15 在深递归、共享、数字与投影程序上比较，12 个镜像逐字节相同、129 组结果/退出码/marker 相同。另保留工作版严格兼容比较。
- `logs/constraints-before.log` 中三项简单操作误要临时寄存器，大联合写入超出 B 型距离，冲突分支阻断其他分支。新增延后常量、直接寄存器加、零寄存器、条件错误退出和以短分支跳过 JAL 的远错误路径。支持 Access [op, site] 按操作确定访问及宽度，`examples/Access.vt` 是同一逻辑位置读 4 写 8 的例子。含 16 个动态目的的 6136 字节镜像已核对正常、冲突和越界三条路径。程序阐释见 tests/state_cases.py 中 constraints。
- `python3 tests/machine.py ./guest release/Verto.elf --rounds 128` 19 类通过 2244 次状态执行，再次自编一致。下一项全量运行新增的 `tests/state_cases.py`，继续复查语法负对照、访问顺序，最终在新目录执行一键复验。

## 第十一阶段 · 合并试跑

- `sh verify.sh --core-only --out build/combined1 --measure-jobs 2` 25 项通过。这次在开发目录执行，原始 v15 Node.js 套件已独立跑过一遍。当前源码与 ELF SHA-256 分别以 ed571881、558c9563 开头。最新三代编译器相同，g2 与 g3 各执行 3001437119 条客体指令，累计领取 456380384 字节，未归还堆峰 28447360 字节，栈峰 208 字节。
- 另外执行 `python3 tests/frontend.py ./guest release/Verto.elf` 和 `python3 tests/trees.py ./guest release/Verto.elf`，补齐 v2 ASCII 等价、任意树的结构化读写、Cell 重建、不同位置同叶序、530 个非字节符号跨页。新命令已经加入验证脚本。下一条命令从新解压目录执行 `sh verify.sh`，交付目录另行生成。当前还未标记完成。

## 第十二阶段 · 完全覆盖仍检查名称

- 在 M 代独立复验过程中进一步检查双字段替换的解析结果。原先两个字段都更新时展开会消掉整个目标名，导致未声明目标也能编译。先用四份负例复现，见 logs/owner-before.log。现在在解析期保留 EditOwner，只确认词法绑定，不引入任何旧值访问。同时把平台的两个辅助规则与旧项目加载、通用编码规则分别命名。
- 重新运行 `python3 tests/frontend.py ./guest release/Verto.elf` 得到 53 份正例、112 次运行、44 份正对照拒绝，以及 128 个 ASCII 的 v2 等价检查。补充机器测试 267 份、原始 19 类全过。N 代从 Pages 引导后已重编一次，二进制与自身相同。下一项是 N 代重新从头执行完整的隔离目录复验。

## 第十三阶段 · 干净目录完整验收

- 完成。将最新源码与发行镜像导出到新的空目录，执行 `sh verify.sh --out build/proof`。26 项全部通过，耗时 410.58 秒。见 [全程日志](logs/full-run.log)、[分项记录](logs/final/summary.json) 和 [核对表](docs/Verification.md)。原始 v15 及起步测试、两种位置规则、两种迷宫、19 类机器、补充平台和兼容差分没有剩余失败项。
- 发行源 SHA-256 为 `6f813654ccf12d28f06d5e25350f7301ab328f854912cab6e4c28dc85c7b67d9`，g1、g2、g3 和交付 ELF 均为 `ff85b7d2a9447526b7b73a9ac1547c42e338e9edf59764f2bcde5a1c1dec4270`。各编译和执行相同的 9 个独立程序。g2 和 g3 每次 3,008,511,143 条指令，累计分配 456,723,616 字节，未归还峰值 28,459,648 字节，栈峰值 208 字节。另经原 accept/bootstrap.py 分别从发行版和 pages 独立验证。
- 再运行 `python3 tests/mixed.py ./guest release/Verto.elf`。提案串联例与 150 组不同位置和写入顺序的组合程序共 2,056 次执行通过。手册中五份独立语言程序、入门命令、机器诊断、Swap 和 Pointer 实际指令均已核对。新增组合测试和清单校验现已接入一键脚本。
- 后续可在新目录运行 `sh verify.sh --replay logs/final/summary.json`。成品包含 28 项检查。新的日志写入独立的 build/verify-* 目录。需要另一组随机数据时去掉 --replay 及其参数。使用限制见 [改动说明](docs/Changes.md)。

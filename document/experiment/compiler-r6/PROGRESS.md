# r6 追踪表

工作副本为本目录。history/r5 为冻结的发行包。后续从 src 维护，release 为再生输出。所有目标均为 RV64I 离线环境。

| 需求 | 入口 | 检查 | 预定证据 |
|---|---|---|---|
| A1、A3 | ReadRows、release/rebuild.sh | v2 独立引导、两种配置固定点与九个客体 | bootstrap |
| A2 | Core | 六规则差分、执行计数与破坏对照 | core |
| A4、A5、A6 | 模块、发布规则 | 再生、修改、回退、依赖与阅读路线 | modules、文档 |
| R1、R4、R6 | Runtime 领取、构造、扫描和归还 | 静态调用关系、冷启动、小堆、长链、隔离自编 | runtime |
| R2、R3 | 强制、发布、观察 | 别名、跨回收、快照、故障 | sharing |
| R5、T3 | 请求与系统适配 | 进程与缓冲服务互换、故障 | service |
| T1、T2 | 物理布局与寄存器 | 改偏移、换寄存器、换传递序列，检查访问 | targets |
| L1、L2、L4 | 语言前端 | 原始正反、两种投影、树、迷宫 | regression |
| L3、L6 | 状态实现 | 双种子真实执行和失败 | machine、platform |
| L5 | 显式旧入口 | 历史字节与新语义差分 | legacy |
| 7.4 | 新内核探针 | 核对客体用量与分配守恒 | measure |

## A · 起点
附录 A 五个哈希、原始 DELIVERY.sha256 通过。原 r5 自举、语法、规则、提案、平台与成本说明已读。运行 cd history/r5 后 sh verify.sh --out ../../build/start --replay logs/final/summary.json。见 logs/r5-full.log。下一步建立单独的 Verto 源码迁移检查并用 r5 直接读 v2 源。

## B · 纯语法检查点

从 r5 经 tools/Migrate.vt 一次性编辑得到 bridge/Syntax.vt。第一稿将内部键的每个旧投影都改为 v2 观察，编译成功，但自编在 24,000,000,001 步触发执行器上限。该记录按失败保存。检查表键、位域和字节的表示后改用重复变量，保留要求观察完整树的六处规则。修订后两次自编相同，重新编译第一稿也复现 r5 生成的同一 ELF。禁旧版开关两代一致，拒绝 tests/legacy-parts.vt，正式版输出 A。Core 比对 361 组停止结果和失败，4 组未停止前缀。日志见 logs/stages/b*。复现命令为 make guest 后 sh bridge/check.sh build/check-b，最近产物为 build/check-b/b.elf。下一项为 C，单一维护来源。

完整 A 复验已结束，28 项全部通过，475.673 秒。B 另过 r5 的 compat、legacy_suite、history、frontend 和 state_cases 对照。历史哈希与命令见 logs/stages/a.json 及 b-*.log。

## C · 模块与发布

sh tools/publish.sh ./guest history/r5/release/Verto.elf build/c。清单 src/Modules 规定顺序，逐个输入完整文件。名字行和带定位的单文件由 tools/Publish.vt 输出。以 r5 编译 build/c/Verto.vt 产生 G1，再由 G1 编译它产生 G2。两个 ELF 均与 B 相同，源码哈希差异来自分散的声明、职责注释与定位行。见 logs/stages/c.log。下一个变更为 ClaimSlot、MakePair、归还路径，随后移除临时 Transition 目录。保留 B 作为可恢复检查点。

## D · 贯通分配

在 C 上接入 Runtime/FreeList、Heap、Node 与 Compilation/Dependency，使用 Cell 保存旧链头、动态读取后继。联合编辑先给出新链头，调度器将最后读旧值的领取移到前面。Pair 先写子字段再发布标签。按 C 的发布步骤编译三代，G2 等于 G3。保持指令位置的过渡版可用原 Allocation.c 与 r5 位点交叉验证。把旧窗口步长改为 128 字节，双反转输入 0 到 127，检查 35 次扫描、131 次归还与 125 次复用。logs/stages/d* 为中间记录。旧观察器无法计入堆外静态输出，单独的常量 OK 对照会报打印数不合。E 要分开统计输出和分配。恢复可从 B 或 r5 种子直接编译发布源码。

## E1 · 新运行时

已删除 Transition/Execution.vt。RunStream 的普通规则和 Cell 经 RuntimeSteps、SelectChange、SelectTransfer 产生运行时分支。回收改为显式根扫描、队列标记和线性归还。共享改为显式帧，同槽发布。服务接口处理获准前缀与完成数。第一次组合时旧指令标签与词法身份有重名，r5 拒绝，marker 78。改为按职责独立声明、命名后，sh tools/publish.sh ./guest history/r5/release/Verto.elf build/e，r5 直接编译输出的 Verto.vt 得到 G1，G1 编译同一源码得 G2，G2 编译得 G3，cmp 通过。最近可用 release/Verto.vt 和 release/Verto.elf。G2 与 G3 均为 695448 字节。独立复测两个迷宫、前端、旧例、状态和更新。历史 101 份源码逐一执行，46 次拒绝，12 份程序 129 次执行。FailingProjection 的 127 字节输入两次均失败并且零输出，旧观察器从 Nil 临时借出的字段读到堆地址 268439520，未规定的 marker 为 15。新 Nil 无链，得到 0。tools/legacy.py 核实全部指针和规定的诊断。下一步为目标变体和独立观察器。

## E2–E5 · 目标与边界

以 tools/Observe.h 独立遍历回收前的可达图并记录执行 PC、分配代号与同槽发布。E2 建立可替换的偏移、寄存器、指令选择、配额、方言和流服务。E3 的栈检查用了十六进制转换不接受的小写字母。修正为大写后，E4 仍在普通 Echo 生成阶段失败。减去栈检查或对齐运算仍失败。新增 9 条指令触发奇数尾部补齐，原 AlignState 直接用寄存器号 0，流式程序在绑定表中找不到对应角色。E5 改为共享 AlignPackets，两个入口各自传入 0 或 Zero。使用原 50 亿步预算，命令同 E1，将 build/e 换为 build/e5，见 logs/stages/e5.log。可用的 release 为 E5，698976 字节，G2 等于 G3。历史迁移快照的 bridge/check.sh 单独设置 60 亿步。

先定 tests/impact.json 的允许范围，再运行 make observers 和 python3 tools/variants.py build/check-targets --jobs 4。四份完整配置分别进入固定点，另四份用于资源不足与回收。用小堆的 Sharing 观察到第 33 次领取的槽仅发布一次，扫描序号从 4 到 5 后重新观察了同一代。错误链头分别在 53、55 步退出 1，零输出。下一项是把动态对照、完整历史重放与独立构建接入统一复验。

## E6–E7 · 依赖复核

旧状态路径中还残留指令 Addi 和探针寄存器号。将物理指令、字宽、探针和状态退出分别移入 Target，模式、词法、生成跳转和版本改用独立身份。E6 对照 Copy、Access、Pointer、Swap 与 E5 产物完全一致。E7 同步注释并把栈边界交给镜像。见 logs/stages/e7.log。以 sh tools/bootstrap.sh build/chain-dev build/start/chain 从 A 已重建的种子重新走发布和四次编译，G2、G3、直接自编产物三者一致，见 release。python3 tools/account.py build/measure-dev build/chain-dev --seed build/start/chain/g3.elf --jobs 3 核对三代各 9 个程序、19 次独立执行。配置替换后运行 python3 tools/runtime.py build/runtime-dev2 build/config-dev，三类非法链头与两个观察器反例全部通过。下一阶段为 F 的干净构建、覆盖率与复验。

## E8 · 名称复查与历史反例

把 Back、Read、Block 等复用身份拆成按职责命名的词法、项目、访问、指令和跳转身份。发布后自编 G2 和 G3 一致。见 [逐代输出](logs/stages/e8-build.log)。全量执行 `sh verify.sh --out build/candidate` 时，[历史回归](logs/stages/e8-history.log) 在 Numeral 的空输入上发现两个执行器都退出 1 且无输出，但旧标记 0 在新程序成了 1。保留失败判据并缩小到 [Publish.vt](tests/runtime/Publish.vt) 的单字节输入 A。

[修复前的轨迹](logs/stages/e8-stale.csv) 第 196 步已经发布 Nil，目的槽仍带有 268435456 和 68256。第 264 步的 Atom 也仍带着旧的延迟入口。直接读旧内容不会改变这个例子的正常输出，错误观察器却会沿 Nil 的废弃参数误读出内部身份。问题出在跳过无关读取时也跳过了清理旧槽。

## E9 · 退役延迟参数

[ShareValue](src/Runtime/Delay.vt) 在写标签前清除无用的目的字段，保留对未选中来源的零次读取。重用原步骤 `sh tools/publish.sh ./guest build/start/chain/g3.elf build/e9`，以重建的 r5、G1、G2 依次编译同一份 build/e9/Verto.vt，G2、G3 相同后更新两份 release 文件。`python3 tools/legacy.py history build/e9/history --compiler build/e9/G2.elf` 复测 129 次，Numeral 的所有输入恢复一致。

复查命令如下，运行前先进入工程根目录。检查输出应为 A，[清理后的记录](logs/stages/e9-clear.csv) 中两个 published 事件的末两项分别为 0、0 和 50348288、0。全量入口还通过相反字段布局复查这次清理，故意跳过清理的副本由观察器拒绝。

```sh
set -eu
make observers
d=$(mktemp -d build/payload-XXXXXXXX)
./guest release/Verto.elf < tests/runtime/Publish.vt > "$d/Publish.elf"
printf A | VERTO_AUDIT="$d/events.csv" ./build/observer "$d/Publish.elf" > "$d/output"
printf A | cmp - "$d/output"
grep published "$d/events.csv"
```

## F · 初版构建、验收与包外复验

`sh verify.sh --out build/verified-e9` 用时 693.232 秒，[40 组命令](https://github.com/anreonyr/Verto/blob/95fb4a7b944e3efb54afac3f7f28818f37bbc703/document/experiment/compiler-r6/logs/final/summary.json) 退出均为 0。r6 的 21 项、逐代资源核对、冻结 r5 的 28 项全部通过。见 [终端汇总](https://github.com/anreonyr/Verto/blob/95fb4a7b944e3efb54afac3f7f28818f37bbc703/document/experiment/compiler-r6/logs/final/verify.log)。以 `sh bridge/check.sh build/checkpoint-b-e9 build/verified-e9/bootstrap/history/g3.elf` 另行重放可选 B 快照，[两个固定点、旧分派对照和差分](logs/stages/b-replay.log) 均通过。

可恢复的发行对为 [release/Verto.vt](release/Verto.vt) 和 [release/Verto.elf](release/Verto.elf)。清单、实测代码和证据以本包为准。复现本次种子用 `sh verify.sh --replay logs/final/summary.json`，重新抽取附加种子用 `sh verify.sh`。任一命令出错后保留该次目录，先读 summary.json 和对应子命令日志，再用新目录复做。

`python3 tools/package.py collect build/verified-e9` 从通过的工作目录提取证据。`python3 tools/package.py zip ../Verto-Compiler-r6.zip` 核对并生成清单和归档。新目录解压后的复验另交 Verto-Compiler-r6-checks.zip。它以 ZIP 的 SHA-256 绑定检查结果，相关记录保留在包外，避免归档在复验后改变。

## 跨批次观察修复

r5 与初版 r6 在 x5 改指另一位置后均读到两次新内容。修复见[观察依赖](docs/Architecture.md#保存的是哪一次观察)。本轮运行 `sh verify.sh --out build/check --jobs 4 --replay logs/final/summary.json`，使用初版记录的种子。共 1,031.441 秒，[40 组命令](https://github.com/anreonyr/Verto/blob/c6694b4f121299dd6d9932b88e7eb3ec9921c1e0/document/experiment/compiler-r6/logs/final/summary.json) 全部通过，见[终端汇总](https://github.com/anreonyr/Verto/blob/c6694b4f121299dd6d9932b88e7eb3ec9921c1e0/document/experiment/compiler-r6/logs/final/verify.log)。G2、G3、直接自编与发行 ELF 逐字节一致。另用种子 39、42 完成 7,168 次[初态扩展](tests/extra/snapshot_states.py)。归档与清单按当前版本重新生成，初版包外报告只适用于初版。

## R1 · 声明收集与失败观察顺序

以 `c6694b4` 的发行对为对照。保留原来的行头匹配、正文和参数的观察次序，按声明顺序登记时只取下一次查找一定需要的表的外层。通用 Find、Core、Runtime 和目标代码生成规则均未改动。见[逐项推导](docs/Architecture.md#名字表需要保留到哪一步)、[回归和复验](docs/Verification.md#声明顺序复验)及[资源取舍](docs/Costs.md#声明收集的同输入对照)。

从冻结种子重建，G2、G3、发行版及其直接自编结果完全相同。本次先独立启动冻结历史复验，随后用 4 个任务重放原种子，运行当前版检查。历史部分在汇总之前核对了同次运行的命令、种子、日志散列、冻结清单及 28 项退出状态。[41 组命令](https://github.com/anreonyr/Verto/blob/22d32bd357f10db67220ad026fb0bde6d55db4ef/document/experiment/compiler-r6/logs/final/summary.json) 通过 r6 的 21 项、资源核对和 r5 的 28 项，见[终端汇总](https://github.com/anreonyr/Verto/blob/22d32bd357f10db67220ad026fb0bde6d55db4ef/document/experiment/compiler-r6/logs/final/verify.log)。报告中的 `elapsed_seconds` 从当前版驱动启动时算起，更早的历史复验起点另记在 `history_started_utc`。常规入口仍是 `sh verify.sh --replay logs/final/summary.json`。另用 39、42 两个种子复测了 7,168 次跨批次观察。

[读者帧定位](tests/extra/scope_stack.py) 只在临时执行器中记录最后写入栈字的指令。定位脚本限定两个已计量的发行镜像，先核对输入与客体计数。每处返回槽都核对五次相邻写入，按各自的符号表映射调用方。位于第一条规则之前的返回点记作 null。在 `22d32bd` 完成上文的同输入复验后，可继续核对[峰值记录](logs/r1/frames.json)。

```sh
set -eu
git show c6694b4f121299dd6d9932b88e7eb3ec9921c1e0:document/experiment/compiler-r6/logs/final/execution/production/symbols.tsv > build/before/symbols.tsv
python3 tests/extra/scope_stack.py build/before build/costs build/frames.json
cmp build/frames.json logs/r1/frames.json
```

## R2 · 按读取次序组织标签

从 `22d32bd` 追踪到两种写入。[BindKey 的中间表](docs/Architecture.md#哪些写表操作需要立刻产生可查的表) 仍供下一条规则读取。Measure 和 Locate 只在排布结束后交出标签索引。两者在同一形状的行上操作，消除了 PrependRow 按参数个数分派的路径。对相同的 R1 源码生成完全相同的 ELF，客体栈峰值从 103,624 B 降至 47,088 B。[各自自编](docs/Costs.md#标签排布的同输入对照) 和固定输入分开计量。

用同一个 [表测试入口](tools/tables.py) 实测了三种局部改动。把 GroupBucket 里已有的桶键移到待检查行之前，initial-old-a、initial-old-b、third-initial 的首错分别从 66、65、66 变成 65、66、65。先强制 LabelRows 再交出桶，duplicate-header 和 duplicate-before-hit 会由成功变成拒绝。将同桶登记改为悬挂的嵌套 Put，48 个观察结果不变，但 1,024 个同桶标签的栈从 176 B 升至 81,960 B。最终版通过[这两类检查](docs/Verification.md#标签表复验)，另以独立计数器重放两版的所有长表输入。

全量复验重放上一轮种子，沿用四任务配置。冻结 r5 先单独启动，本轮实际执行 28 项。在当前版驱动中核对其命令、种子、日志、清单和各项退出状态，再并入[R2 汇总](https://github.com/anreonyr/Verto/blob/ef7f352075c253d6bb0285efa7c08ad092173d13/document/experiment/compiler-r6/logs/final/summary.json)。`history_started_utc` 与 `started_utc` 分别给出两个起点。当前版及历史链的常规复验入口仍为 `sh verify.sh --replay logs/final/summary.json`。另以种子 39 和 42 完成 7,168 次跨批次初态复验。

[峰值定位](tests/extra/scope_stack.py) 同时核对读者帧和遍历帧的组成。两版符号表各自对应字节相同的前缀，计量未修改客体。R2 自编的峰值中，遍历路径占 41,920 B，记录在[按写入位置分类的栈快照](logs/r2/frames.json)里。

## R3 · 在分组时逐行完成规则检查

从 `ef7f352` 的峰值回溯到 LowerRules。原遍历在每个规则串结点都留下返回时写证明的工作。分组只向前读一次这层串，能直接消费当前格。保留空程序拒绝、整行检查与共享子树的完成证明。分组到达末尾，才按可达性筛选。推导依据是[每条规则的来源](docs/Architecture.md#哪一层规则必须完整观察)，改动只涉及 [Loop.vt](src/Compilation/Loop.vt) 中的 LowerRules 和 GroupRows。Core 和 Runtime 均未动。

[回归](docs/Verification.md#规则检查复验)用两个相反方向的错误、未用的规则、项目路径和共享求值验证顺序。仅去掉原检查会漏检 21 例，另 6 例先报其他错误。另一次试验裁去了字段位置，导致项目的错误单元名被后面的错误抢先。已把反例加入测试，保留字段的完整位置。

[分阶段记录](logs/r3/depth.json)与[峰值快照](logs/r3/frames.json)分别记录单次遍历的最大深度与全栈最高时刻。固定输入，少推入的对子数恰好等于 2,505 条规则。新的峰值在 CheckTables。见[同输入、各自自编与长串](docs/Costs.md#规则检查的同输入对照)。

本轮按 R2 的种子重放，四任务并行。冻结的 28 项 r5 检查提前独立启动，当前版驱动在汇总前核对该次命令、日志、清单、种子与全部退出状态。[R3 汇总](https://github.com/anreonyr/Verto/blob/ddc90bbc6c986383b53765e72f5a79985de9f347/document/experiment/compiler-r6/logs/final/summary.json)的 `history_started_utc` 和 `started_utc` 分别记录两个起点。日常复验仍用 `sh verify.sh --replay logs/final/summary.json`。另以种子 39 和 42 重放 7,168 次跨批次初态。

## R4 · 在首个字段通过时观察共享来源

从 ddc90bb 的 CheckTables 复现了裁去字段位置会改变首错的 30 个项目输入。只改成功构造也有相同的 30 例变化。保留 FreshField 的原始 Id 和失败实参，单独让检查者在首个成功的字段处取得共享来源。没有字段时不要求来源。详见[字段位置的推导](docs/Architecture.md#字段位置要观察到哪里)和[两份负对照](docs/Verification.md#字段位置复验)。

[分阶段计量](logs/r4/depth.json)确认自编时 CheckTables 的最大遍历深度从 2,662 降到 13。固定输入时指令和累计分配均略降。两版各自自编时出现额外一次回收，已用[两个 G3 的 PC 计数](logs/r4/collector.json)分离这部分开销。[峰值快照](logs/r4/frames.json)还记录了 TestLiteral 保留的返回点，见[资源分解](docs/Costs.md#字段位置的同输入对照)。

沿用 R3 的种子和四任务配置。冻结历史检查提前启动，核对本次命令、日志、种子、清单和 28 个退出状态后汇总。正式版的自举通过后，第一次运行变体检查时发现纯 v2 的 Dialect 仍用旧参数调用 TreeModule，导致该配置第二代编译失败。已同步[纯 v2 入口](variants/v2/Syntax/Dialect.vt)，重新运行全部变体及其下游检查。其余独立组继续运行，最终在同一轮核对各组日志和产物，完成计时、文档核验与 21 项验收。[R4 汇总](https://github.com/anreonyr/Verto/blob/9cd3c2ad3eb88a1c794ae8140bf2adb1b1be84c9/document/experiment/compiler-r6/logs/final/summary.json) 的 retries 保留了[首次失败日志](https://github.com/anreonyr/Verto/blob/9cd3c2ad3eb88a1c794ae8140bf2adb1b1be84c9/document/experiment/compiler-r6/logs/final/logs/variants-before-fix.log)和复跑范围。正常复验使用 `sh verify.sh --replay logs/final/summary.json`。

另用种子 39 和 42 重放 7,168 次跨批次初态。R4 各项专项复验及所需的 R3 文件列在[复验步骤](docs/Verification.md#字段位置复验)中。

## R5 · 在普通指令分支直接翻转奇偶位

以 [9cd3c2a](https://github.com/anreonyr/Verto/blob/9cd3c2ad3eb88a1c794ae8140bf2adb1b1be84c9/document/experiment/compiler-r6/src/Target/Image/Relocation.vt#L66-L72) 为基准。从 499 个 Invert 的保存位置回到最外层 AlignPackets，按实际进入顺序确认 500 个等待位置。两个调用者都从 `.` 开始，标签只传递，普通指令只在两种确定位之间转换。变更范围为 [AlignPackets](https://github.com/anreonyr/Verto/blob/93876bf78ecf08065ed742084dfd3acc44f8c3bb/document/experiment/compiler-r6/src/Target/Image/Relocation.vt#L66-L72) 的最后两个分支。修改没有涉及地址递增、Core、Runtime 和寄存器绑定。

[回归](docs/Verification.md#指令对齐复验) 纳入 T1。两个入口的 126 种排列、20 组观察、14 组长串与三种破坏性对照分别核对补齐、失败顺序和栈增长。[实际轨迹](logs/r5/trace.json) 区分了对齐内外的 Invert。[成本表](docs/Costs.md#指令对齐的同输入对照) 对两份源码分别固定输入，并记录新峰值所在位置。

采用 R4 的记录种子。冻结的 r5 检查先独立启动，核对执行命令、种子、日志、清单和 28 个检查的退出状态后，与当前版四任务复验一起汇总。开始时间分别见[本轮记录](https://github.com/anreonyr/Verto/blob/93876bf78ecf08065ed742084dfd3acc44f8c3bb/document/experiment/compiler-r6/logs/final/summary.json)的 `history_started_utc` 和 `started_utc`。直接复验使用 `sh verify.sh --replay logs/final/summary.json`。

## R6 · 在排布时推进位置

以 [93876bf](https://github.com/anreonyr/Verto/blob/93876bf78ecf08065ed742084dfd3acc44f8c3bb/document/experiment/compiler-r6/README.md) 为基准。旧峰值 347 个读者中，323 个等待 NextPC，18 个等待 AdvanceData，其余 6 个仍有独立工作。[按生成者和读者追踪](logs/r6/trace.json) 确认这些位置都来自 Machine。固定包沿共享地址串前进，块长和越界仍在原来的读取位置观察。普通操作从已经读出的 PC 接续，避免早先保存的起点持有后面的全部地址。详见[推导](docs/Architecture.md#位置推进何时可以完成)和[两份输入的实测](docs/Costs.md#位置推进的同输入对照)。

[114 个用例和 36 组增长样本](docs/Verification.md#位置推进复验) 纳入 T1，另做 4 种单点破坏、前端和项目差分、三代程序对照及两组初态重放。保留固定头之外的合成混排样本。它揭示了读取许多带不同 Data 前缀的旧位置时反复走块长的代价。

重放 R5 的种子。冻结的 r5 检查先独立启动，核对命令、日志摘要、种子、清单和 28 个退出状态后与本轮四任务检查汇总。两次开始时间记在[本轮记录](logs/final/summary.json)的 `history_started_utc` 和 `started_utc` 中。全量重放用 `sh verify.sh --replay logs/final/summary.json`。

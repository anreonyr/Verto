# 自举与语义迁移

## 可以删掉哪些中间文件

正式构建只需要随包的历史链、[当前模块](../src/Modules)、[发布规则](../tools/Publish.vt)、执行器和构建脚本。运行 `sh release/rebuild.sh` 会生成新的工作目录。所有比对都针对完整字节序列。发行副本仅用于核对或最后一次直接自编。

```text
v15 → Bridge → work → tree → Pages → r5
                       ↑       │
                       └───────┘ 复编 r3

重建的 r5 编译 Publish.vt → 发布程序读 95 个模块 → S
重建的 r5 编译 S → G1
       G1 编译 S → G2
       G2 编译 S → G3
   发行版编译 S → direct
```

历史链由 [原始脚本](../history/r5/release/rebuild.sh) 执行，保留 tree 与 r3-again、历史 g1 至 g3 的比较。当前链由 [bootstrap.sh](../tools/bootstrap.sh) 执行。S 共 6,119 行，253,616 字节。下表是当前版本的校验值。

| 对象 | SHA-256 | 解释 |
|---|---|---|
| 历史 r5 | `ff85b7d2a9447526b7b73a9ac1547c42e338e9edf59764f2bcde5a1c1dec4270` | 能直接解析 S，无新增种子 |
| S | `a0ebb8ecffe93c6b6056915677299d957ce0c2114484c8fd786cd0577d8d27ac` | 与 release/Verto.vt 逐字节相同 |
| G1 | `4ac63d636647b170610b40d82c2cc61ddc759f2ee817dc5d4b47a595e120d877` | 自己运行于 r5 内核，已经知道怎样生成新 Runtime |
| G2、G3、direct、发行 ELF | `121e0eb6cae40b75583d9cafa03e1b68dd7b411b51c8ac9bdfdf5a55c24e9b31` | 自己和所生成的流程序都用新 Runtime |
| 关闭旧分派的稳定代 | `fac58faf5006c173b711ad0ce2b6c8a1b6b50e4e8ddd5ef85b744ab53c9aa303` | 独立配置，比较本配置内的连续自编 |

[独立驱动](../tools/independent.py) 另编原始 v15 Guest.c，从重建过的 r5 比对每代。再向只有 guest、G2 及源码的目录送入输入，清空环境，在客体只可用字节读写和退出服务的条件下重建 G3，另编并执行四个流程序。[隔离结果](../logs/final/independent/result.json) 和 [各代另编九个程序](../logs/final/measure/report.json) 分别回答是否依赖历史文件和是否仍能编译其他程序。

## 迁移决策

- A 在独立副本核实 [原始身份](../logs/stages/a-inputs.json)，逐字节比对原包 355 份文件并复验 28 项。历史材料及种子留在 [history/r5](../history/r5/)。
- B 的 [一次性编辑规则](../tools/Migrate.vt) 只识别 r5 编译器里使用的写法。它区分竖排树、字段、位串、单项包装、尾部及调用边界。源程序中 `(x)` 构造的单项树写为 `[x]`，`(x : ~)` 规范化为 `[x]`，`(x : rest)` 保留开放尾。位串的分组保留。调用 `F(x,y)` 传一棵 `[x, y]`。旧投影要逐个判断表键是规范的字节、名字脊或位字段，还是确实必须强制叶序观察。前者用重复变量整树比较，后者保留观察。
- 第一稿在自编达到 24,000,000,001 步时陷入预算上限。这个结果计为失败。修正过多的键观察后，旧内核上的过渡快照自编为 5,143,021,349 步。可选 `sh bridge/check.sh build/bridge-check` 为该快照单设 60 亿步，检查 [Syntax.vt](../bridge/Syntax.vt)、两种入口和 Core。它不参与正式引导。见 [中间实测](../logs/stages/b.log)。
- C 以概念和唯一声明拆分，同一阶段编译的 ELF 保持一致。D 先贯通 FreeList，E 再移走直接排列内核的 Kernel，替换分配、回收、调用、比较、输出与服务。保留真实的失败和修正过程见 [进度](../PROGRESS.md)。当前正式预算为 50 亿步。

## 固定 Core

历史 [Inputs.json](../history/r5/baseline/check/Inputs.json) 内的 Rewrite.vt 共 670 字节，SHA-256 为 `b9f940eb35a24c8d3fcfd479edda42654886f4e311c75db421f48c7b67a62666`。每份历史引导源码各保留一次。当前 [Rewrite.vt](../src/Core/Rewrite.vt) 去掉首行空名字表后为 696 字节，SHA-256 为 `467e6f2b4061411d3eaeef7e25398e61a9c69729b5078c8e12fcab8332ee1b83`。发行单元中必须恰有一份这个块，每条规则只有一个定义，原字节块出现零次。以后改动须说明原因、重做差分、同步更新冻结值。

| v1 关系 | 对应 v2 定义 | 必须能区分的输入 |
|---|---|---|
| Step 的 `(((p) : x) : ((q) : y))` | [Step](../src/Core/Rewrite.vt#L3) 保留原 pair，以 q 的路径读 x，以 p 的路径读 y，连同原 pair 给 Apply | 交换两个不同的选择键。坏端点返回 `~` |
| Apply 的 `((l),(r),(a : b))` | [Apply](../src/Core/Rewrite.vt#L7) 解开两项成功包装，l 在 `[a : b]` 上运行，r 在 `[b : a]` 上运行 | 左右不对称的模板。任意一侧失配不能伪造成功 |
| Connect 的路径或叉 | [Connect](../src/Core/Rewrite.vt#L12) 中 `[~]` 为到达，路径下一段 `~` 选头，`[~]` 选尾。先拦截非法单项，非单项分叉才在同一 w 上递归并 Join | 到达空树返回 `[~]`。越界或单项路径非法返回 `~`。不选中的故障子树不能被强制 |
| Join 的 `((x),(y))` | [Join](../src/Core/Rewrite.vt#L19) 同时成功才输出 `[[x : y]]`，保留结果包装和开放尾 | 仅左成功、仅右成功、两边空树成功互不混淆 |
| Settle 的 `Next (Step pair,pair)` | [Settle](../src/Core/Rewrite.vt#L23) 交付一步结果及旧 pair | 失配时要能取回当前 pair，不能用空树代替 |
| Next 的 `(~,pair)` 与 `((next),_)` | [Next](../src/Core/Rewrite.vt#L24) 对失配停止并返回旧值，对成功解包后递归 | 包装的空树也能成功。畸形输入没有兜底候选 |

[差分](../logs/final/execution/diff/differential.json) 将两套 Core 各编为 ELF，配合 [独立树模型](../tools/core_diff.py) 逐项核对 361 组有限结果、选中失败及未触发故障。另有 4 组重复重写，仅比较 200,001 步的未停止前缀。未证明其永不停止，预算退出也不计为语言拒绝。

## 核实真实执行

[Endpoint](../src/Main.vt#L13) 让两端交换模板。模板取出左、右、右下的有效负载，结果入口以字节起始，下一步停止。实际编译必经 [CompilePacket](../src/Main.vt#L15)。在 [定位测试](../tools/execution.py) 中，测试编译器只在链接输出末尾附加 Verto 自己生成的符号数据。先比较完整前缀等于未经修改的发行 ELF，再用符号地址统计普通发行版的真实 PC 访问。符号别名保留在 [表内](../logs/final/execution/production/symbols.tsv)。

- [实测覆盖](../logs/final/execution/production/coverage.json) 含 Copy、Swap、Positions、Cells、显式 v1 与自编译。一次正常编译在 Step、Apply、Connect、Join、Settle、Next 的入口计数依次为 2、1、4、1、2、2。流式与状态编译分别核对 Runtime 生成路径。将 Join 成功分支改成 `~` 后，[三个对照](../logs/final/execution/mutation/negative.json) 均从可编译变为退出 1 且无产物。
- 正式版的 [ReadRows](../src/Syntax/Dialect.vt#L4) 识别外部名行后精确的 `//%v1` 行，接受 LF 和 CRLF。默认代码经 [TreeText](../src/Syntax/Quotes.vt#L6)，只有显式旧源码进入 [SeedRows](../src/Syntax/LegacyRows.vt#L4)。生产模块先由发布规则组成同一编译单元，通过该默认入口，模块片段不会被当成 95 个独立应用。
- [关闭分派](../variants/v2/Syntax/Dialect.vt) 后，从重建的稳定代编译该配置，再以同一配置源码自编两次。核对 [真实访问](../logs/final/execution/v2/coverage.json)、[配置固定点](../logs/final/variants/v2/result.json)、[逐例对照](../logs/final/execution/cases/dialect.json)。纯 v2 前端 51 正、44 反，显式 v1 对照 4 份仅正式版接受。样例按完整输出逐项比，预期静态冲突比较两次拒绝及空输出。

## 从 r5 的位置找回同一职责

行号指 [r5 的发行单文件](../history/r5/release/Verto.vt)。r6 地址可经位置表对应到新单文件。状态选择和流式运行在两条不同的分支。

| r5 入口与行 | 在 r6 先看 | 迁移后的职责 |
|---|---|---|
| Main 6889、CompilePacket 6856 | [Main](../src/Main.vt#L48)、[CompilePacket](../src/Main.vt#L15) | 请求、返回、端点交接 |
| ReadRows 1058 | [ReadRows](../src/Syntax/Dialect.vt#L4)、[TreeText](../src/Syntax/Quotes.vt#L6)、[SeedRows](../src/Syntax/LegacyRows.vt#L4) | 默认 v2 与显式兼容 |
| Native 3129、GateCode 3149 | [Native](../src/Evaluation/Projection.vt#L42)、[GateCode](../src/Target/ISA/RV64I/Indirect.vt#L11) | 需求与间接调用指令分开 |
| ProgramImage 3269、PlatformChoice 3280 | [ProgramImage](../src/Compilation/Program.vt#L8)、[PlatformChoice](../src/Target/ABI/Platform.vt#L8) | 流程序与状态协议 |
| Kernel 4001 | [RunStream](../src/Runtime/Process.vt#L18)、[StreamTarget](../src/Target/Build.vt#L30)、[LowerStep](../src/Compilation/Dependency.vt#L9) | 逻辑关系、配置组合、依赖和选指令的分界 |
| MakePair 4176、ClaimSlot 5538 | [NewPair](../src/Runtime/Node.vt#L11)、[AllocateSlot](../src/Runtime/Heap.vt#L5)、[TakeFirst](../src/Runtime/FreeList.vt#L8) | 两个字段写完才发布。重用前读取当前链头 |
| Scan 5651、Release 5731 | [CollectRoots](../src/Runtime/Collection.vt#L7)、[TraceEdges](../src/Runtime/Collection.vt#L44)、[SweepArena](../src/Runtime/Collection.vt#L68)、[ReturnSlot](../src/Runtime/FreeList.vt#L15) | 不借用活对象的孩子保存遍历状态 |
| Image 6188 | [Image](../src/Target/Image/Stream.vt#L19)、[Locate](../src/Target/Image/Relocation.vt#L17) | 布局、链接、重定位 |
| Realize 6283、ScheduleCopies 6784 | [Realize](../src/Machine/Resources.vt#L4)、[ScheduleCopies](../src/Machine/Copy.vt#L7) | 排除活跃资源和处理复制环 |

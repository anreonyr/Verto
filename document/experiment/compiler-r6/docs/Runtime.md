# Runtime 在哪里结束，目标从哪里开始

[RunStream 所在模块](../src/Runtime/Process.vt) 汇合普通 v2 规则。每次编辑的接收者和新内容写成 Cell，寻址、块名和分支条件由 Tree 表示。`FieldValue [oldHead, NextFree]` 表示这次执行时应观察的字段。编译器在生成代码时只知道它的关系，实际地址要等客体运行。

[生成前的逻辑块](../logs/final/modules/graph/steps.txt) 由一个只替换 Main 的 [Verto 检查入口](../tests/inspection/Main.vt) 读出。[LowerStep](../src/Compilation/Dependency.vt#L9) 展开有限的 Sequence 和 Commit，分别把 Cell 和控制转移交给 [SelectChange](../src/Target/ISA/RV64I/Runtime.vt#L5) 与 [SelectTransfer](../src/Target/ISA/RV64I/Runtime.vt#L52)。临时包装到此消去。循环保留为跳转，动态参数存在寄存器、栈或堆中。这条路径没有给语言加寄存器类型或专用 Runtime 指令。流程序的匹配与返回代码和 Runtime 使用同一组接口。

## 一次空闲槽的完整旅程

先运行 [FreeList.vt](../tests/runtime/FreeList.vt)。AB 得 AAB，BA 得 BBA，空输入得 E。把后继字段的所属槽改错，AB 退出 1 且无输出。正式分配器从当前节点读取后继，示例里传入的 link 到此消失。

1. [AllocateSlot](../src/Runtime/Heap.vt#L5) 的 ClaimSlot 先看 FirstFree。空链在前沿还有空间时直接领取，满时进 Scan。非空链先核对范围和对齐。只有通过检查的头进入 FromFree。若后继就是头本身则失败。
2. [TakeFirst](../src/Runtime/FreeList.vt#L8) 将 `oldHead <- #first` 命名一次。联合编辑的两个目的分别为 FirstFree 和 ClaimedSlot。新链头来自 `[oldHead, NextFree]`，领出值是 oldHead。[StillNeeded](../src/Compilation/Dependency.vt#L24) 检查另一边的内容和地址基址。[OrderChanges](../src/Compilation/Dependency.vt#L15) 先保存旧头，再用它作地址读后继。内存读位置使用覆盖前的值，读取完成即允许覆盖。[ReturnSlot](../src/Runtime/FreeList.vt#L15) 的次序相反，先把旧头存到已脱离的槽，再发布新头。
3. [FieldOffset](../src/Target/Layout/Node.vt#L12) 在默认布局把空闲槽的 NextFree 放在偏移 0，与活对象标签共用一字。[Home](../src/Target/ABI/Lifetimes.vt#L5) 把 FirstFree 和 ClaimedSlot 映射为 Free 和 Acquired，[Pinned](../src/Target/ABI/Registers.vt#L6) 分别给 x23、x26。x26 的旧值已死，可直接保存领出值。这次无需另借临时寄存器。两项共同更新在这里没有不可解的环。一般状态复制环交给 [ScheduleCopies](../src/Machine/Copy.vt#L7)。
4. 读 [小堆实测](../logs/final/runtime/heap/witness.json) 的 `reclaimed.Pair` 与 `reused_lifetime`。[Walk.vt](../tests/runtime/Walk.vt) 收到按序的 0 至 31 共 32 个字节。第五次扫描第 5,123 步归还槽 268437376，此前领取序号为 61。第 5,185 步从该槽取出后继 268437344 的操作开始。表中的 PC、地址和数据为十进制，指令字为十六进制。

| 步 | PC | 指令字 | 旧读者和结果 |
|---:|---:|---|---|
| 5185 | 67016 | `000b8d13` | `addi x26,x23,0`，先保存 268437376 |
| 5186 | 67020 | `000bbb83` | `ld x23,0(x23)`，旧 x23 的最后读者是本条基址。只读一次，得到新头 268437344 |
| 5187 | 67024 | `03ab8263` | 若 x23 等于 x26，跳到错误出口。此时两值相异 |
| 5188 | 67028 | `000d3c23` | 清 268437400 的 MarkLink。该槽以第 66 次领取重新计入 |
| 5189 | 67032 | `00018067` | 通过 x3 返回构造者，x26 仍是旧头 |
| 5190 | 66908 | `005d3423` | 将头 268435680 写到 268437384 |
| 5191 | 66912 | `00ad3823` | 将尾 33554496 写到 268437392 |
| 5192 | 66916 | `014d3023` | 在 268437376 写 PairTag 65784，两个子字段均已就绪 |

同一个槽的两次生命以领取序号区分。这个输入共 129 次复用。控制组覆盖空链、单槽、多槽、扩展、无可归还槽和耗尽。把头改成 Nil、前沿或未对齐地址的 [负对照](../logs/final/runtime/controls/result.json) 会在危险读取前退出 1。提前发布标签或伪造重合的探针地址则触发观察器失败。这里检查内部链表不变量，未承诺能恢复任意内存损坏。

## 启动、回收与进展

- [ProcessStart](../src/Target/System/Process.vt#L5) 按当前 ABI 装入进程起点。[ColdStart](../src/Runtime/Process.vt#L6) 初始化空根、前沿、Nil 和证明计数，先请求 OpenRegion。可写段提前保留地址，[RegionService](../src/Target/System/Memory.vt#L6) 授予其中的有效前缀，零容量直接失败。堆从 `0x10000000` 起，保留到 `0x200000000` 之前。默认初始 1 MiB。领取首个节点前不必申请参数树。
- [CollectRoots](../src/Runtime/Collection.vt#L7) 从 ActiveArgument、LocalValue、CurrentValue、OwnerHead 和显式栈区间取根。栈从 `0x02000100` 起，栈顶后的位置未使用。[GuardFrame](../src/Target/ISA/RV64I/Runtime.vt#L79) 在显式入栈时检查靠近 `0x02fff000` 的界限，x2 保持为进程栈。此检查只覆盖显式帧。帧中的返回地址在堆外。
- [EnqueueRoot](../src/Runtime/Collection.vt#L30) 通过独立的 MarkLink 在对象内串起待访问链。NilValue 为非零结束标志，已经入链的节点不会再入链。[TraceEdges](../src/Runtime/Collection.vt#L44) 遇 Pair 跟随两个子节点，遇 Delay 只跟随所捕获的参数。Nil 和 Atom 不再展开。[SweepArena](../src/Runtime/Collection.vt#L68) 按槽线性扫描，存活的清标记，其余先接回空闲链。遍历过程中不需要新堆节点。
- [AfterSweep](../src/Runtime/Heap.vt#L44) 在释放不到当前容量四分之一时请求增长，当前服务按上限截断翻倍。拒绝增长后仍允许领取已归还槽。AllocationRetry 没有回到扫描的边，确实无槽时只失败一次。固定 1,024 字节下 Echo 接受 32 字节，33 字节只经历一次收集和一次增长请求就退出 1。零容量连读取都不发起。
- [控制流检查](../logs/final/modules/graph/flow.json) 覆盖 92 个标签及扫描可达的 23 个块。直接申请只来自 InputNext、ConstructPair、PairWithTail、MakeSuspension。强制求值时先保存读者，随后用户体可正常申请。检查副本在收集路径插入申请，验证能识别循环。另在同一份普通 Walk ELF 的 PC 68444 观测到 `ecdff06f` 回跳到 68136，三组输入的回跳数为 0、1、32,769。

## 共享、保存与再观察

对 [Sharing.vt](../tests/runtime/Sharing.vt) 输入四次拼接的 `abcdefgh`。运行关系如下，明细见 [共享判据](../logs/final/runtime/sharing/witness.json) 和 [原始事件](../logs/final/runtime/sharing/first/events.csv)。

| 步 | 回收序号 | 槽 268436480，第 33 次领取 |
|---:|---:|---|
| 3021、3026 | 4 | 领取并构造 Delay，参数 268435456、入口 69096 |
| 3096 | 4 | 第一次观察进入 OpenDelay，保存读者和同一目的槽 |
| 3140、3142、3144 | 4 | 两个子字段就绪，发布 Pair 后恢复读者 |
| 6357 | 5 | 经过一次真实回收，再次观察同代同槽，两个字段仍为 50351104 和 50352672 |

结果为 LRLR。该代只求值一次并发布一次。空输入选到故障，退出 1，未发布。另用 [Unobserved.vt](../tests/runtime/Unobserved.vt) 从 F 找到故障入口，S、D、W 各构造了悬挂式，故障入口实际访问次数为零。F 进入一次。发布策略见 [两条返回路径](Architecture.md)。

[Publish.vt](../tests/runtime/Publish.vt) 专门核对空值和原子。发布 Nil 之前清掉捕获参数及延迟入口，Atom 则保留身份并清掉旧入口。这样无需读取结果中未定义的字段。两个字段布局都对照 [实际写入](../logs/final/runtime/sharing/cleared/default/events.csv)。在 [故障副本](../logs/final/runtime/controls/stale/result.json) 里跳过清理，普通输出仍为 A，观察器应明确报告 stale delay payload。

[Versions](../tests/runtime/Versions.vt) 的一组初态在 x8+24 依次读 `0x1f1e1d1c1b1a1918`、写零、读零。第一次使用保存值时，更新已经发生。计划提前取回受威胁的内容，别名再次读取看到当前版本。[NoRead](../tests/runtime/NoRead.vt) 只写同一地址，未使用的旧 Form 不产生载入。两程序各换三组初态。

## 服务契约

[ReceiveInput](../src/Runtime/Stream.vt#L5) 请求一个块，只有完成数为正才构造这些字节的节点。读到零为 EOF。[ValidateBytes](../src/Runtime/Stream.vt#L44) 先验证完整结果，[SendOutput](../src/Runtime/Stream.vt#L67) 再按完成数推进发送游标，只重发未完成的后缀。写零和超过请求长度的答复都走失败。已经承诺的候选失败不能触发另一候选重做 I/O。[SystemService](../src/Target/System/Process.vt#L32) 区分内存、字节和退出请求。

默认 [ByteService](../src/Target/System/ByteService.vt#L6) 每次通过 Linux 63 或 64 请求一个字节，退出用 93。逻辑暂存区有 8 个字，每个字表示一个原子地址 `0x03000000 + 256 × 字节值`。备用 [缓冲适配器](../variants/buffer/Target/System/ByteService.vt) 使用从 `0x04000000` 起的测试内存和脚本游标。执行器预装输入并读取结果，客体执行读写循环，不发原读写系统调用。两种实现都保留退出协议。

[12 组服务测试](../logs/final/runtime/service/results.json) 共 21 次流执行，每个观察入口分别运行。脚本的正数限定此次可完成的字节数，`-4` 触发 EINTR 重试，`-2` 模拟零完成，`-1` 表示不可恢复失败。相同授予条件下比较逐项请求、完成和输出。附加多字节授予用独立模型核对。写 `abcdefghijkl` 依次完成 4、2、失败时只能留下 `abcdef`。见 [请求和答复对照](../tools/service.py)。

## 目标替换与后续移植

| 试验 | 改动范围 | 区分依据 |
|---|---|---|
| T1 | [Payload](../variants/layout/Target/Layout/Payload.vt) 只互换 8、16 | [默认](../logs/final/runtime/targets/default/Fields/addresses.json) 对槽 268435680 先写 268435688 再写 268435696。[换位](../logs/final/runtime/targets/layout/Fields/addresses.json) 读写地址都反向，标签仍在基址。ABxyz 两边都得到 BAABxyz |
| T2 | [绑定](../variants/registers/Target/ABI/Registers.vt) 交换 x5/x6、x8/x14、x23/x26，池从 x30、x31 改成 x31、x29。[寄存器复制](../variants/registers/Target/ISA/RV64I/Copy.vt) 用 add | [默认](../logs/final/runtime/targets/default/Walk/reuse.json) 的 `000b8d13` 换成 [另一实现](../logs/final/runtime/targets/registers/Walk/reuse.json) 的 `000d0bb3`，保存同一旧值。x2 不变。池不足时普通编译失败且无输出，诊断入口得到 E05 |
| T3 | [ByteService](../variants/buffer/Target/System/ByteService.vt) 只换字节服务 | [二进制输入](../logs/final/runtime/service/binary/buffer/service.csv) 所有字节无损，缓冲路径的读写系统调用总数为零。短传输和失败只推进已完成的部分 |

三个配置都另测长链回收和共享，见 [运行矩阵](../logs/final/runtime/targets/witness.json)。改动前后 Runtime 和语言代码哈希相同，见 [范围核对](../logs/final/modules/impacts.json)。配置给编译器选择它要生成的目标。编译器自身要在相应目标上再次生成，才会使用该配置的 Runtime。

实际 Build 为 x86-64 Linux，Host 为离线执行器中的 RV64I ELF64 Linux 字节流，Target 为 RV64I 流式与寄存器/普通内存状态约定。测试服务只用于验证边界。未来可先保留 Linux 和 ELF，提供 AArch64 布局、ABI、选择、编码、寻址及重定位，交叉编译并在目标执行器上闭合自举。随后固定 ISA 换启动、服务、映像和调用约定。每步都应核对同一 Runtime 哈希、逻辑事件、程序输出及本目标内固定点。当前没有第二种 ISA 或 OS 的实测结果。

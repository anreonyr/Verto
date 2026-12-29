# 从维护动作读 r6

修改入口是 [src/Modules](../src/Modules) 列出的模块。[位置表](../logs/final/modules/locations.tsv) 按名字给出模块、局部行、发行行和定义种类。以下两条路线分别解释流式值程序与机器状态程序。

## 先分清什么会变

| 概念 | 代码中的判别办法 |
|---|---|
| Name | 名字由声明与作用域决定。外部名在首行列出。`!Word` 声明身份，`?Word` 引用或匹配该身份。同样的字节输出无法证明两个名字或两棵树相等。见 [语言说明](../history/r5/docs/Language.md)。 |
| Tree | 空树、名字或具有头和尾的树。`[x]` 多一层包装，`(x)` 只分组。重复变量比较整树。 |
| Site | 承担位置角色的任意 Tree。`&cell` 取得它，未要求读取这个位置的内容。 |
| Form | 承担内容角色的任意 Tree。`#cell` 保留完整分叉。对普通树的 `#` 是叶序观察。 |
| Cell | 由 Site 和 Form 构成。复制保留目的 Site，取来源 Form。迁移保留 Form，换到另一 Site。 |
| 物理位置 | 由目标的 `Access` 和 `Location` 决定的寄存器或一段字节。两个不同 Site 可以覆盖相同字节。映射、权限和重叠分别核对。 |
| 绑定 | 某一候选或局部作用域中，名字与所匹配的值或位置的关系。`::` 同时保留整体。绑定本身不要求一次机器读取。 |
| 版本 | 同一位置在不同更新边界的内容。`IncomingForm` 保存初始来源，`Prior` 记录旧内容，`Current` 请求当前状态。跨阶段保存由 [SaveAcross](../src/Machine/Snapshot.vt#L35) 安排。 |
| 观察 | 当比较、分解或外部输出确实需要内容时求取它。保存过的 Form、保存过的 Site 和通过 Site 再读是三种操作。 |

## 模块图

箭头表示谁使用谁。右侧多个分支会在目标构建入口汇合。

```text
Main
 ├─ Project → Syntax → Rule → Structure
 ├─ Core → 六条固定规则
 └─ Compilation/Program
     ├─ StreamImage → LowerRules → Evaluation → Target/Build
     │                                      ├─ RunStream → Runtime 各关系
     │                                      ├─ RuntimeSteps → 依赖排序 → 选指令
     │                                      └─ ABI + Layout + System + ISA → Image
     └─ PlatformChoice → StateDecision → Machine
                                        ├─ 求值、地址、版本、存活与传递计划
                                        └─ ABI + ISA + System → StateImage
```

完整 [模块边图](../logs/final/modules/dependencies.dot) 与 [逐规则边表](../logs/final/modules/dependencies.json) 包含标签、模板名等保守引用。名称相连并不必然发生动态调用。比如 `Settle → Next → Settle` 由重写是否成功控制，`ScheduleCopies → RetireCopy → ScheduleCopies` 消除依赖或打破一个复制环。Runtime 的 `Go` 回边在生成的客体内执行。没有理由让空闲链表为了一个偏移再调用编码器。依赖检查从 [RunStream](../src/Runtime/Process.vt#L18) 递归追踪，外部只经过 Compilation/Dependency、Structure/Tree 和 Structure/Choice 的符号。`LowerStep` 等向 Target 过渡的规则从外层接入。

### 路线一 · 从 Main 到共享 Delay 发布

1. [Main](../src/Main.vt#L48) 对普通源码走 [Input](../src/Main.vt#L6) 和 [ReadProgram](../src/Syntax/Source.vt#L34)。[ReadRows](../src/Syntax/Dialect.vt#L4) 只给显式旧标记分派兼容分支。[CompilePacket](../src/Main.vt#L15) 把入口和规则作为两个端点交给 [Settle](../src/Core/Rewrite.vt#L23)，最终 [ProgramImage](../src/Compilation/Program.vt#L8) 确定目标。
2. 流程序进 [StreamImage](../src/Compilation/Program.vt#L13)、[LowerRules](../src/Compilation/Loop.vt#L134) 和 [Native](../src/Evaluation/Projection.vt#L42)。[Share](../src/Evaluation/Sharing.vt#L26) 为相同的封闭规则体保留别名，[EndTerm](../src/Evaluation/Continuation.vt#L66) 决定返回、跳转和观察的需要。这里的代码共享与下面同一逻辑值只求一次分别检查。
3. [BuildStream](../src/Target/Build.vt#L6) 选择 [StreamTarget](../src/Target/Build.vt#L30)。[EntryTable](../src/Target/ABI/Entry.vt#L6) 将 Suspend、Inspect、Publish 和 GiveBack 接到构造、观察、返回 Pair 和普通返回。[RunStream](../src/Runtime/Process.vt#L18) 把这些块及收集器交给 [RuntimeSteps](../src/Compilation/Dependency.vt#L7)。它们是编译时树，链接以后才按输入执行。
4. 跟随一个真实客体。[Constructors](../src/Runtime/Node.vt#L17) 为悬挂式保存参数和延迟入口，最后写 Delay 标签。[ObserveValue](../src/Runtime/Delay.vt#L6) 读当前标签。[ForceDelay](../src/Runtime/Delay.vt#L11) 仅在标签匹配时进 OpenDelay。[SuspendReader](../src/Runtime/Continuation.vt#L27) 将原值所在槽和读者一起保存，回收可找到它。新值返回 [ProcedureCalls](../src/Runtime/Continuation.vt#L6)，看栈顶决定接收者。
5. 若直接返回 Pair，[ReturnPairValue](../src/Runtime/Delay.vt#L26) 经 [AttachPair](../src/Runtime/Node.vt#L5) 在原槽写完两个子字段再写 PairTag。其他结果由 [ShareValue](../src/Runtime/Delay.vt#L45) 复制必要字段，最后在 PublishKind 更新标签。两条路径在 RestoreDelay 汇合。第二个别名看到已变的标签，直接回到自己的续延。[同代、同槽和跨回收轨迹](../logs/final/runtime/sharing/witness.json) 将此路径与另一个未选择的故障分支区别开。

### 路线二 · 从 Swap 到指令

1. 读 [原样输入 Swap](../history/r5/targets/Swap.vt)。`#a => #b` 和 `#b => #a` 使用同一个旧状态。[PlatformChoice](../src/Target/ABI/Platform.vt#L8) 看到默认寄存器协议，[DefaultPlatform](../src/Target/ABI/Platform.vt#L14) 为前两个数据位置指定 x5、x6。[IncomingCells](../src/Machine/Version.vt#L4) 只记录初值来源。
2. [StateDecision](../src/Machine/Version.vt#L11) 让普通规则对符号 Cell 求值，[ResultCell](../src/Machine/Version.vt#L59) 分开目的和来源。[Realize](../src/Machine/Resources.vt#L4) 排除活跃和受保护的资源。[CheckedPlan](../src/Target/ISA/RV64I/Condition.vt#L7) 在必要的分支内安排 [AcrossPhases](../src/Machine/Snapshot.vt#L14)，[OnePhase](../src/Machine/Phase.vt#L4) 先检查写冲突，再进入 [PlanPhase](../src/Target/ISA/RV64I/Transfer.vt#L6)。
3. [ScheduleCopies](../src/Machine/Copy.vt#L7) 找不到安全的第一个目的。[RetireCopy](../src/Machine/Copy.vt#L21) 先存一份待覆盖的值，[Redirect](../src/Machine/Copy.vt#L27) 改写剩余读者。以 x5 为首个目的时，次序是 `t ← x5`、`x5 ← x6`、`x6 ← t`。复制旧 x5 的最后一位读者是第一条指令，旧 x6 的最后一位读者是第二条。借不到 t 则报告 E05。
4. [CopyRegister](../src/Target/ISA/RV64I/Copy.vt#L6) 在默认配置选 `addi rd, rs1, 0`。[RV64I](../src/Target/ISA/RV64I/Encode.vt#L63) 编码，[StateImage](../src/Target/Image/State.vt#L11) 输出 ELF。状态程序省去流式堆及收集器。[逐代测量](../logs/final/measure/report.json) 包含 Swap 的真实状态。改用 [另一份复制实现](../variants/registers/Target/ISA/RV64I/Copy.vt) 会换指令，交换关系和受保护的值仍应相同。

[首页 Swap 命令的原始轨迹](../logs/stages/e9-swap.json) 显示这一次借用 x11。三个指令字依次为 `00028593`、`00030293`、`00058313`。x5 和 x6 对换，x7 仍为 `0x5555aaaacccc3333`。轨迹还保留了每一步的寄存器值，可直接检查什么时候允许覆盖旧 x5。

### 错误应归谁

普通源码拒绝时编译器退出 1 且 stdout 为空。平台诊断入口单独走 [Explanation](../src/Main.vt#L18)。签名与只读约束在 Platform 和 Location 处理，冲突看 [Agreement](../src/Machine/Conflict.vt#L7)，活跃性与临时池看 [FreeRegisters](../src/Machine/Resources.vt#L37) 及 RetireCopy，运行时动态地址和重叠看 [CheckAddress](../src/Target/ISA/RV64I/Address.vt#L6) 与 [CheckOverlap](../src/Target/ISA/RV64I/Overlap.vt#L33)。流式输出先由 [ValidateBytes](../src/Runtime/Stream.vt#L44) 验证，服务失败和分配耗尽走 Abort。执行器超限、陷阱、观察器发现不变量被破坏都使验证本身失败，故意破坏的测试必须核对具体原因。

## 名称和修改成本评审

| 原写法或风险 | 本轮决定 | 复核点 |
|---|---|---|
| Work | 按活跃区间分成 ClaimedSlot、PendingChain、TracedNode、LeftKind 等 | 在 [Home](../src/Target/ABI/Lifetimes.vt#L5) 才能看到哪些逻辑值共用一个寄存器。 |
| Here | 比较和遍历的局部标签分成 CompareNodes、ResolveTail、WalkReturn 等 | 读回边时能指出将重新观察哪棵子树。 |
| More | 读取、输出和比较各自使用 InputNext、SendRemainder、CompareNested 等 | 部分写入后只继续剩余前缀以外的字节。 |
| Ready | 项目组合用 ProjectReady，状态计划用 PlannedPhases，领取完成用 SlotReady | 三个阶段的成功值不能相互替代。 |
| Finish | r5 有注释及带宾语的命名。保留 [FinishRow](../src/Rule/Candidate.vt#L62) 和 [FinishPlatform](../src/Machine/Copy.vt#L36)，遍历退出用 FinishWalk | 有明确宾语的局部结束点可保留。 |
| Back、Read、Block、Label | ReverseArrow、TailFirst、ReturnConstructor 分开。ProjectRead 与 ReadAccess 分开。InstructionPacket、WholePattern 与代码标签 Label 分开 | 词法、模式、访问权、物理包分别有唯一声明。 |
| 短名字 | 顶层用 PascalCase，局部按角色用 lowerCamelCase。保留局部 x、xs，位宽 i12、u64 等沿用惯例 | 传递多个版本时写清 oldHead、detached、destination 等对象。 |

首行是外部名字行，可为空。源码使用 ASCII、LF、四空格层级与 `;;` 注释。简短的树关系直接写出。需要位置时才引入 Cell。引入 `<-` 时要核对局部失败和求值时机，不能把带有失败次序的候选按字母排序。[TakeFirst](../src/Runtime/FreeList.vt#L8) 就地命名 oldHead，把是否能读取后继的判断留给 [AllocateSlot](../src/Runtime/Heap.vt#L5)。

检查程序 [modules.py](../tools/modules.py) 比对 95 个模块、1,424 个名字、来源行、清单次序和 RunStream 可达的 235 个名字。它还在通用辅助函数中藏入一次 Pinned 调用，确认依赖审计会失败。[review.py](../tools/review.py) 复核文档位置、发行哈希、逐代资源、分配指令、共享轨迹与验收表。对名称含义、末次读取、发布顺序和边界的判断来自上述代码走读，自动检查只验证能机械核实的部分。

## 再生和独立修改

[发布驱动](../tools/publish.sh) 只按清单搬运路径、NUL、完整模块、NUL。[Publish.vt](../tools/Publish.vt) 先组合外部名行，再输出带 `;; @source` 的原始正文。片段依赖同一名字表，完整编译单元经 v2 入口解析。位置表第一行的身份名按源模块追溯。编译单元有且只有一个维护来源。

[单文件对照](../logs/final/modules/publication/publication.json) 将发布输出直接接到编译器，同时从保存的单文件另编一次。只改 Main 内成功诊断 `OK` 为 `Changed`，两路都要得到相同的新 ELF 和可观测的新诊断。撤去覆盖后两路复现发行字节。[替换范围](../tests/impact.json) 在构建前列出允许修改的文件，[实际变化](../logs/final/modules/impacts.json) 记录逐项差异及越界负例。

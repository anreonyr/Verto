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
| 版本 | 同一位置在不同更新边界的内容。`IncomingForm` 保存初始来源，`Prior` 记录旧内容，`Current` 请求当前状态。跨阶段保存由 [SaveAcross](../src/Machine/Snapshot.vt#L49) 安排。 |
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
2. 流程序进 [StreamImage](../src/Compilation/Program.vt#L13)、[LowerRules](../src/Compilation/Loop.vt#L137) 和 [Native](../src/Evaluation/Projection.vt#L42)。[Share](../src/Evaluation/Sharing.vt#L26) 为相同的封闭规则体保留别名，[EndTerm](../src/Evaluation/Continuation.vt#L66) 决定返回、跳转和观察的需要。这里的代码共享与下面同一逻辑值只求一次分别检查。
3. [BuildStream](../src/Target/Build.vt#L6) 选择 [StreamTarget](../src/Target/Build.vt#L30)。[EntryTable](../src/Target/ABI/Entry.vt#L6) 将 Suspend、Inspect、Publish 和 GiveBack 接到构造、观察、返回 Pair 和普通返回。[RunStream](../src/Runtime/Process.vt#L18) 把这些块及收集器交给 [RuntimeSteps](../src/Compilation/Dependency.vt#L7)。它们是编译时树，链接以后才按输入执行。
4. 跟随一个真实客体。[Constructors](../src/Runtime/Node.vt#L17) 为悬挂式保存参数和延迟入口，最后写 Delay 标签。[ObserveValue](../src/Runtime/Delay.vt#L6) 读当前标签。[ForceDelay](../src/Runtime/Delay.vt#L11) 仅在标签匹配时进 OpenDelay。[SuspendReader](../src/Runtime/Continuation.vt#L27) 将原值所在槽和读者一起保存，回收可找到它。新值返回 [ProcedureCalls](../src/Runtime/Continuation.vt#L6)，看栈顶决定接收者。
5. 若直接返回 Pair，[ReturnPairValue](../src/Runtime/Delay.vt#L26) 经 [AttachPair](../src/Runtime/Node.vt#L5) 在原槽写完两个子字段再写 PairTag。其他结果由 [ShareValue](../src/Runtime/Delay.vt#L45) 复制必要字段，最后在 PublishKind 更新标签。两条路径在 RestoreDelay 汇合。第二个别名看到已变的标签，直接回到自己的续延。[同代、同槽和跨回收轨迹](../logs/final/runtime/sharing/witness.json) 将此路径与另一个未选择的故障分支区别开。

### 路线二 · 从 Swap 到指令

1. 读 [原样输入 Swap](../history/r5/targets/Swap.vt)。`#a => #b` 和 `#b => #a` 使用同一个旧状态。[PlatformChoice](../src/Target/ABI/Platform.vt#L8) 看到默认寄存器协议，[DefaultPlatform](../src/Target/ABI/Platform.vt#L14) 为前两个数据位置指定 x5、x6。[IncomingCells](../src/Machine/Version.vt#L4) 只记录初值来源。
2. [StateDecision](../src/Machine/Version.vt#L11) 让普通规则对符号 Cell 求值，[ResultCell](../src/Machine/Version.vt#L59) 分开目的和来源。[Realize](../src/Machine/Resources.vt#L4) 排除活跃和受保护的资源。[CheckedPlan](../src/Target/ISA/RV64I/Condition.vt#L7) 在必要的分支内安排 [AcrossPhases](../src/Machine/Snapshot.vt#L14)，[OnePhase](../src/Machine/Phase.vt#L4) 先检查写冲突，再进入 [PlanPhase](../src/Target/ISA/RV64I/Transfer.vt#L6)。
3. [ScheduleCopies](../src/Machine/Copy.vt#L7) 找不到安全的第一个目的。[RetireCopy](../src/Machine/Copy.vt#L21) 先存一份待覆盖的值，[Redirect](../src/Machine/Copy.vt#L27) 改写剩余读者。以 x5 为首个目的时，次序是 `t ← x5`、`x5 ← x6`、`x6 ← t`。复制旧 x5 的最后一位读者是第一条指令，旧 x6 的最后一位读者是第二条。借不到 t 则报告 E05。
4. [CopyRegister](../src/Target/ISA/RV64I/Copy.vt#L6) 在默认配置选 `addi rd, rs1, 0`。[RV64I](../src/Target/ISA/RV64I/Encode.vt#L63) 编码，[StateImage](../src/Target/Image/State.vt#L11) 输出 ELF。状态程序省去流式堆及收集器。[逐代测量](../logs/final/measure/report.json) 包含 Swap 的真实状态。改用 [另一份复制实现](../variants/registers/Target/ISA/RV64I/Copy.vt) 会换指令，交换关系和受保护的值仍应相同。

[首页 Swap 命令的原始轨迹](../logs/stages/e9-swap.json) 显示这一次借用 x11。三个指令字依次为 `00028593`、`00030293`、`00058313`。x5 和 x6 对换，x7 仍为 `0x5555aaaacccc3333`。轨迹还保留了每一步的寄存器值，可直接检查什么时候允许覆盖旧 x5。

### 保存的是哪一次观察

令 x5 指向 A，A 内为 17，B 内为 34。逻辑位置 x 的映射为 `['D', ['?', 'p'], 8]`，其中 p 映射到 x5。先保存 `#x`，把 x5 改为 B，再同时要求旧值与重新寻址的值。[独立样例](../logs/final/novel/snapshot-form.vt) 应依次读 A、改 x5、读 B，得到 17 和 34。初版 r6 会先改 x5 再读两次 B。多写一个无关内存字时，间接位置的保守别名检查恰好触发了提前保存，掩盖了缺陷。

[ContentSource](../src/Machine/Content.vt#L4) 保留表达式的嵌套关系。设 `R` 是 x5，`D(e)` 是以 e 为地址的 8 字节位置。三种表达式的观察边界不同。

| 需求 | 归约后的操作数 | x5 即将改写时 | 改写之后 |
|---|---|---|---|
| 保存旧内容 | `Prior(D(Current(R)))` | 读 A，保留 17 | 复用 17 |
| 保存旧指针再读 | `Current(D(Prior(R)))` | 只保存 A 的地址 | 读此时 A 的内容 |
| 重新寻址 | `Current(D(Current(R)))` | 无需保存 | 读 B |

[Observations](../src/Machine/Snapshot.vt#L34) 对同一棵树作两种查询。先从剩余批次按树序列出全部 Prior。再对每个尚未保存的 Prior，从其位置向内找参与寻址的 Current。常量与直接位置没有子读者。间接位置递归到地址表达式，加法递归到两边，读内存得到的地址还可以继续依赖更内层的读。遇到另一份 Prior 就停在其边界，由它自己决定何时保存。单独出现在未来批次的 Current 不会因此提前执行。

[LosesValue](../src/Machine/Snapshot.vt#L46) 将最终位置和这些依赖位置逐个与本批实际写入比较。任一项可能被覆盖，才在发布前用 [KeepOld](../src/Machine/Snapshot.vt#L60) 保留该值。遍历只决定哪些旧值需要保存。实际求值仍由 [ObtainWord](../src/Target/ISA/RV64I/Transfer.vt#L41) 按原顺序执行，地址先于载入，加法左侧先于右侧。缓存以完整操作数为键，跨批次仅保留还有读者的 Prior。同批写冲突继续按物理位置判断，写 x5 与写它指向的内存可以同时成立。

### 名字表需要保留到哪一步

[SourcePaths](../src/Syntax/Source.vt#L4) 将同一份规则交给声明收集和引用解析。[DeclareUnit](../src/Project/Publication.vt#L35) 也用这条路径建立单元作用域。文件末尾的声明可以决定开头的引用。组内的 [Scoped](../src/Rule/Binding.vt#L24) 和局部候选的 [ReadArms](../src/Rule/Local.vt#L55) 则保留自己的作用域和遮蔽关系。

[旧实现](https://github.com/anreonyr/Verto/blob/c6694b4f121299dd6d9932b88e7eb3ec9921c1e0/document/experiment/compiler-r6/src/Syntax/Scope.vt#L151-L175) 在每行把 `Decl [body, Root, Decl [args, Root, Declare [head, Head, Root, env]]]` 作为下一轮的环境。递归调用进入下一行时，环境可以仍然悬挂。等查找真正需要这张表时，求值器必须同时记住很多等待旧表的读者。

以两行规则为例，先匹配行头 1、行头 2，然后才需要最后一张表。此时先检查第 2 行的正文，再检查参数。第 2 行的声明需要旧表，才轮到检查第 1 行的正文和参数。实际登记却从第 1 行的规则头开始，随后是它的参数、正文，再轮到第 2 行。把这两种次序混在一起会改变先遇到哪个错误。

| 规则 | 必须保留的内容与次序 | 可以消除的等待 |
|---|---|---|
| [Collect](../src/Syntax/Scope.vt#L164) 和 [RowNames](../src/Syntax/Scope.vt#L165) | 正序检查整列行头，每行的头都贡献一项 `[head, Head]`。正文和参数仍按原来的嵌套关系等待检查 | 遇到表头后即可交回一个普通串结点。无需在此处打开上行名字表 |
| [Decl](../src/Syntax/Scope.vt#L172) 和 [NamesIn](../src/Syntax/Scope.vt#L173) | 只进入 Block 的表达式。遇到 Application 先检查外层余串，再进参数。遇到 `!` 保留拼写和原有 `[0 : site]`，共享前缀的副本仍有同一来源 | 普通 token 跳过。收集时无需执行查找、判重或展开来源路径 |
| [Reverse](../src/Structure/Tree.vt#L50) | 只消费上述逆序串的外层，恢复声明顺序。名字和来源都原样传递 | 已取到的声明与尚未打开的尾部独立，不必保存递归返回路径 |
| [Declare](../src/Syntax/Scope.vt#L182) 和 [Find](../src/Structure/Name.vt#L8) | 逐项调用 [DeclareAs](../src/Syntax/Scope.vt#L153)。继续保留外部名、根作用域、内层作用域与同来源重复的原有选择 | 只要求本次成功结果形如 `[_ : _]`，不再积累悬挂的旧表。键、内容和未查到的后缀仍按需打开 |

为什么可以提前匹配这一层？对空声明串，直接返回原环境，连空表检查也不增加。对非空串，下一次 Find 的第一个候选是 `[_, ~]`，比较名字前一定要先看到表的外层。新声明会加一行，同来源重复时 Find 已经找到一行，所以每次成功都会返回非空表。最后一项的外层由索取结果的读者需求保证。以此逐项替换即可去掉层叠等待。对未被索取的整个作用域，这些规则依旧不会执行。通用 Find 保留空表不读键、首个命中不读尾部的原行为。

例如在有效的 Main 后追加以下两处错误。

```verto
First _ => !Apple
Other !Apple => ~
Left x =>
    _ => [65]
```

单独保留前两行时报告重复声明的 65。三行同时存在时，缺少分支主体的 70 先出现。若每行刚匹配就立即登记，会错误地先看到 65。即使预先检查所有行头，正文里的错误也可能被重复声明抢先。见[首错对照与复验](Verification.md#声明顺序复验)和[同输入资源对照](Costs.md#声明收集的同输入对照)。

### 哪些写表操作需要立刻产生可查的表

[旧实现](https://github.com/anreonyr/Verto/blob/22d32bd357f10db67220ad026fb0bde6d55db4ef/document/experiment/compiler-r6/src/Structure/Name.vt) 把两种写入都交给 Seek。给出一整行就遮蔽，给出键和值两个字段就检查重复。决定是否要保留中间表，可以从中途有没有读者推导。

| 写入者 | 中间表的读者 | 保留到哪一步 |
|---|---|---|
| [BindKey](../src/Structure/Name.vt#L59) | [GroupRows](../src/Compilation/Loop.vt#L121) 的下一组规则就可能查询此前的定义。可达性、共享和名字分配也交错读写 | [Seek](../src/Structure/Name.vt#L61) 保留跳过的桶。命中后把整行放在已有行前，尾部原样交回，旧值无需先读 |
| [Measure](../src/Target/Image/Address.vt#L55) | [PlaceCode](../src/Target/Image/Stream.vt#L25) 从空表开始。排布期间读的是另一张符号表。短跳布局可能整次被舍弃，最终由 [Image](../src/Target/Image/Stream.vt#L19) 取用标签 | [Insert](../src/Structure/Name.vt#L68) 只把桶键和原行放到逆序串的头部。地址表达式 Virtual 仍可悬挂 |
| [Locate](../src/Target/Image/Relocation.vt#L26) | 机器字排布完毕后才有位置查询，例如 [GatePackets](../src/Target/Image/Relocation.vt#L67) 和 [StateBytes](../src/Target/Image/State.vt#L19) | 复用相同的标签串和 [IndexLabels](../src/Structure/Name.vt#L72)。只保留 WordAt 所需的位置和半包选择 |

两种写入现在共享同一个形状 `[桶键 : 行]`，其中行就是 `[键, 值]`。第一种随时可能在已存在的表上遮蔽。第二种只从空串开始，直到排布结束才交给查询者。原来根据参数个数选择操作的 PrependRow 已移除。

#### 以 A1、B1、A2、B2 为例

1. 只取最终 PC 或指令串，不打开标签。若需要表的外层，原先每次 Seek 都要先看旧表是否为空，因而迟早要走完整条写入链。现在用 Reverse 只走标签串的外层，恢复排布顺序。地址和键的尾部均无需提前读取。
2. [FirstBucket](../src/Structure/Name.vt#L73) 保留 A1 的桶键和原行。[GroupBucket](../src/Structure/Name.vt#L77) 依次用后来行的桶键与 A 比较，将 A2 放到 A1 前，把 B2、B1 留在另一条逆序串里。首个桶的行与后续桶可以分别按需打开。新键在模式中先出现，两个桶键都失败时会先观察到后来写入的键。单行表如果只看外层，连桶键也不需要求值。
3. 若 [InBucket](../src/Structure/Name.vt#L52) 查 B，跳过 A 的整组行。即使 A2 与 A1 是同一标签，这次查找也不能因此失败。若查 A，先处理 A1，再处理 A2，最终表中 A2 在前。对应的完整键和地址始终一起移动。
4. [LabelRows](../src/Structure/Name.vt#L84) 只在该桶的行被要求时运行。每次 [Put](../src/Structure/Name.vt#L15) 先通过 Find 检查已有行，成功一定产生非空表。下一次检查或最终读者必然要求这层外形，故可逐项匹配 `next :: [_ : _]`。同桶的重复键仍按原顺序拒绝，未选中的值可以一直不读。

对剩余桶重复第 2 步即可保持各桶首次出现的次序。对每个被要求的桶重复第 4 步即可保持逐项判重和最新行在前。这一推导只适用于排布期间没有中间读者、输入为标签行的两处调用。若后来增加排布中途的查询，需要在相应位置重新判断读者。见[首错和长表复验](Verification.md#标签表复验)及[资源对照](Costs.md#标签排布的同输入对照)。

### 哪一层规则必须完整观察

[R2 的 LowerRules](https://github.com/anreonyr/Verto/blob/ef7f352075c253d6bb0285efa7c08ad092173d13/document/experiment/compiler-r6/src/Compilation/Loop.vt#L134) 要求 `program :: #[_ : _]`。这里有两个不同的约束。空串不能进来。非空程序必须完整检查，哪怕入口没有引用后面的定义。例如下面三行里，第一个错误是 Apple 的 A。只删掉 `#`，分组可以跳过未使用的 Other，先报 Pear 的 P。再删掉第三行，错误的 Other 甚至会通过编译。

```vt
Main x => x
Other x => Apple
Main _ => Pear
```

先确定有哪些行会到达 [StreamImage](../src/Compilation/Program.vt#L13)。单文件的 [SourcePaths](../src/Syntax/Source.vt#L4) 与项目的 [BindingsOf](../src/Project/Publication.vt#L70) 都用 [CompileAll](../src/Rule/Local.vt#L7)。[EmitRows](../src/Rule/Local.vt#L9) 对普通行用 [Define](../src/Rule/Replacement.vt#L99)，对带局部分支的行用 [RootResult](../src/Rule/Local.vt#L28) 和递归的 [EmitArms](../src/Rule/Local.vt#L101)。它们最终都要经 [CheckRule](../src/Rule/Replacement.vt#L38) 和 [Checked](../src/Rule/Replacement.vt#L36)。一行可能求值失败。一旦成功，它的形状必为 `[[PairTerm, [AtomTerm, name], p], q]`。其中的名字、模式和替换仍可能有待完成的计算。

| 观察位置 | 必须保留 | 可以省去 |
|---|---|---|
| [LowerRules](../src/Compilation/Loop.vt#L137) | `program :: [_ : _]` 排除空程序 | 不再先用完整遍历为整个规则串取得证明 |
| [GroupRows](../src/Compilation/Loop.vt#L121) | 每遇到一个对子，先用 `rule :: #[_ : _]` 完成该行，再解出 name、p、q。先头后尾，当前行失败时不读下一格 | 外层格子只供分组向前移动。分组接管这一步，无须为以后的回程留下对子和阶段 |
| [AddRow](../src/Compilation/Loop.vt#L130) | 保留原来的 p、q、同名行及其顺序。[Lookup](../src/Structure/Name.vt#L50) 随时会读到前面的表 | 这里查的名已经完整，已有表由空表和 [BindKey](../src/Structure/Name.vt#L59) 构成。命中和未命中均有分支，遮蔽不检查重复。夹在两行之间的分组不会引入新的语义失败 |
| [Enter](../src/Compilation/Loop.vt#L103) | 只有 GroupRows 读到空尾后才能从入口查可达性。未用定义、同名的其他分支和局部分支都已检查 | 后续只读分组结果，无人要求原规则串整条外层的完成证明 |

因此每处理完一个前缀，已检查的行与旧遍历相同，表与旧分组处理同一前缀的结果相同。下一格本身若失败，仍在此前缀之后失败。行内仍由 [CompleteTree](../src/Runtime/Traversal.vt#L6) 先走头、后走尾，完成后才写 NodeProof。跨行复用的子树保留原槽和证明。这个推导不改变 [Execute](../src/Rule/Candidate.vt#L102) 或 [RunTarget](../src/Evaluation/Specialization.vt#L8) 的观察要求。

**适用边界。** 若绕过 Checked，手工把空行放在一条内部会失败的规则前，旧遍历可以先报第二行，新分组会先拒绝空行。公开入口不会生成这种行。若增加直接接收内部树的入口，需先重新验证这个前提。

### 字段位置要观察到哪里

在 [R3 的 CheckTables](https://github.com/anreonyr/Verto/blob/ddc90bbc6c986383b53765e72f5a79985de9f347/document/experiment/compiler-r6/src/Syntax/Declaration.vt#L46) 中，形状表和方法表先后接受完整观察。形状表按后声明在前的次序存放模板，每个模板的字段按声明顺序排列。对 `@T [a,b]`，打开 a 就会读到它的整个 Id，然后才开始打开 b。这个顺序能决定编译器报哪一个错。

| 位置的组成 | 谁产生或读取 | R4 的处理 |
|---|---|---|
| 模板名和字段拼写 | [Flush](../src/Syntax/Token.vt#L123) 用 Reverse 恢复完整词。能从 [Spelling](../src/Syntax/Token.vt#L118) 取到 WordToken 时，构成名字的输入字节已通过词法检查 | 仍然按名字判重。取得合法 Id 后，重新遍历这些字节不会再发现新的错误 |
| 字段外层和顺序 | [FieldNames](../src/Syntax/Declaration.vt#L13) 匹配 Id 与分隔符，[FreshField](../src/Syntax/Declaration.vt#L18) 只在 Find 未命中时给出下一个格子 | 必须把所有格子读到末尾，包括没有方法、从未使用的模板。保留完整 Id 及原失败实参 |
| 本地位置 | [StampRows](../src/Syntax/Scope.vt#L9)、[Stamp](../src/Syntax/Scope.vt#L13) 和 [StampOne](../src/Syntax/Scope.vt#L17) 在来源前加 0 或 1。行越靠后，连续的 1 越多 | 前缀只含构造好的方向。检查字段时可以跳过，其他位置仍能使用原路径。[NamesIn](../src/Syntax/Scope.vt#L173) 和 [DeclareAs](../src/Syntax/Scope.vt#L153) 仍以声明位置区分同名来源 |
| 同一单元共享的尾部 | 单文件由 [Compile](../src/Syntax/Source.vt#L7) 传入空串。项目由 [UnitRows](../src/Project/Publication.vt#L39) 传入 `[252 : owner]`。[UnitAddress](../src/Project/Owner.vt#L51) 中各分量的首字符和后续字符仍可能失败 | [ReadRows](../src/Syntax/Dialect.vt#L4) 将同一条 path 交给位置标记和 [TreeModule](../src/Syntax/Declaration.vt#L20)。在首个字段成功后、读下一个格子之前完整观察一次。没有字段时不在这里要求它 |
| 方法签名 | [Signatures](../src/Syntax/Declaration.vt#L29) 可能还有接收者、参数和同名原型待检查 | 所有字段成功后才打开方法表。保留非空方法表的完整观察 |

[ModuleTables](../src/Syntax/Declaration.vt#L23) 只递归携带尚未处理的组、形状表和方法表。原组和 path 留在 TreeModule 的使用点，两个旧的转发规则 MoreTables 和 KnownTables 可以去掉。建表按源码顺序，Put 检查重名并把新模板放在表头。直到打开形状表，字段和方法仍可悬而未决。

[CheckTables](../src/Syntax/Declaration.vt#L44) 的四个位置分别是当前剩余字段、剩余形状、方法和仍需观察的来源。字段用完时转到下一个模板。要走过一个非空格，必须先让 FreshField 成功。此刻若来源非空，就用 `#[_ : _]` 完成它。成功的项目路径至少含 252 和一个名字字节。两个分支之后的替换完全相同，所以共用反向箭头的右侧表达式。之后用空串表示已无待查来源。原来的 Id 和 owner 仍由原结构持有，完成证明只由实际遍历写入。

由此，每次进入下一格前，旧遍历和新规则都已检查相同的字段前缀。首格之前的模板重名、字段格式错误仍可先失败。首格之后，所有本地前缀接向同一条已成功的尾部，后续检查可以只沿字段串向前。最后 [VerifiedTables](../src/Syntax/Declaration.vt#L52) 交出原表，[Receiver](../src/Syntax/Declaration.vt#L73) 和 [FillSlots](../src/Syntax/Update.vt#L45) 仍用完整字段构造接收者和更新。

例如副单元名为 `C!`，源码依次为 `@T [a]` 与 `F x =>`。删掉 a 的位置会让空正文先失败。若把第二行换成 `@T [b]`，重复模板名应在打开任何字段前失败。把两行换成一行 `@T [a,a]`，非法单元名又必须先于第二个 a 的重复检查。见[项目反例及复验](Verification.md#字段位置复验)和[成本分解](Costs.md#字段位置的同输入对照)。

这个推导依赖每次 TreeModule 只处理同一来源的行，位置前缀只由常量方向构成。若将多个单元的字段混放在一张形状表中，或允许前缀包含可能失败的计算，需按新的共享范围重新确定观察点。

### 奇偶性何时可以直接翻转

每包有两个指令槽。读完一个前缀后，`.` 表示已用整包，`*` 表示最后一包还差一字。只有两处产生初值。

- [StreamTarget](../src/Target/Build.vt#L30) 把进程入口、入口表和运行时指令交给 [AlignStream](../src/Target/Image/Relocation.vt#L76)。它传入 `.` 和符号寄存器 Zero。镜像头在对齐范围之外。
- [StateImage](../src/Target/Image/State.vt#L11) 把直接代码和 [StateExit](../src/Target/System/State.vt#L5) 的三条指令一起交给 [AlignCode](../src/Target/Image/Relocation.vt#L75)。它传入 `.` 和物理寄存器 0。可选的 [StateErrors](../src/Target/System/State.vt#L12) 后接，另有六条指令。[Gate](../src/Target/ISA/RV64I/Indirect.vt#L9) 直接使用 Locate，不经过这两处对齐。

[R4 的普通指令分支](https://github.com/anreonyr/Verto/blob/9cd3c2ad3eb88a1c794ae8140bf2adb1b1be84c9/document/experiment/compiler-r6/src/Target/Image/Relocation.vt#L66-L72) 交出原字，把 `Invert parity` 放进下一次调用。下一个输入头只区分标签和指令，直到空尾才要求这一位。若前缀中有 n 条指令，旧位就是在初值上连续应用 n 次 [Invert](../src/Structure/Bits.vt#L100)，中间不读标签名、指令操作数和寄存器。这两个位的翻转都能成功。于是每一步都可以把下一位写进尾部，后续输入仍由下一次匹配读取。

| 当前观察 | 已知为 `.` | 已知为 `*` | 暂不观察 |
|---|---|---|---|
| 标签 | 交出原标签，保留 `.` | 交出原标签，保留 `*` | 标签名、余串、补齐寄存器 |
| 普通指令 | 交出原字，传 `*` | 交出原字，传 `.` | 操作数、余串、补齐寄存器 |
| 空尾 | 结束 | 补一条 `Addi [zero, zero, 0]` | 偶数时不用寄存器，奇数时构造指令也不强制操作数 |

[AlignPackets](../src/Target/Image/Relocation.vt#L77) 仍先区分空尾，再尝试标签，最后才处理普通指令。标签原样保留，所以 [Locate](../src/Target/Image/Relocation.vt#L26) 能把连续或尾随的标签绑定在原地址。标签键和普通操作数维持各自原来的读取点。只要下一个输入头不能产生，先前的翻转都没有引入可能失败的新观察。按前缀长度归纳，两版在下一步面对相同的输入、相同的奇偶值，交出相同的头，或遇到同一处失败。这里说的是对齐规则能交出的前缀。[Append](../src/Structure/Tree.vt#L51) 仍可先反转完整左串，别的消费者也仍可选择只看一个头。

这个推导只覆盖两个实际入口能产生的位。绕过入口，把能失败的计算当作初始奇偶位，并只取普通指令的首项，旧规则可以先交出首项，新规则则会先读这个非法初值。同样不能改为完整观察当前元素。若先舍弃第一条指令再读余串，指令载荷里的失败就应保持未观察。见[竞争失败的实测](Verification.md#指令对齐复验)。[Negate](../src/Structure/Bits.vt#L95) 和 [AbsoluteSite](../src/Target/ISA/RV64I/Transfer.vt#L127) 操作的位由输入决定，继续使用 Invert。

### 位置推进何时可以完成

[R5 的 Locate](https://github.com/anreonyr/Verto/blob/93876bf78ecf08065ed742084dfd3acc44f8c3bb/document/experiment/compiler-r6/src/Target/Image/Relocation.vt#L13-L32) 把当前位置交给下一行。每个固定包留下一次 NextPC，每块 Data 留下一次 AdvanceData。读取最终地址时，后者先检查当前块是否恰好分成八字节一组，再把推进包数加到更早的地址上。于是有两种相反的顺序。行从前向后读，尚未检查的块长从后向前读。把每一行的终点立刻展开会改变首错。

从三个实际入口出发，[Machine](../src/Target/Build.vt#L19)、StateImage 和 Gate 都用 [Origin](../src/Target/Image/Relocation.vt#L7)。此处可以利用三个有限序列的结构。低位是 0、8 到 248，中位是 0 到 255，高位是相邻页对的首项 0 到 254。后者还为虚拟地址提供加一后的页号。每一项的八位组和包序号的各个位继续共享，推进只看序列外形。

| 当前位置 | 如何得到下一包 | 观察边界 |
|---|---|---|
| 低位有后继 | 取低位尾串 | 共享中、高位和两条复位串 |
| 低位到末尾，中位有后继 | 复用低位起点，取中位尾串 | `0x00f8 → 0x0100` |
| 低、中位到末尾，高位有后继 | 两条复位串同时复用，取高位尾串 | `0xfff8 → 0x10000` |
| 三者都到末尾 | [RepeatPC](../src/Target/Image/Address.vt#L23) 的每个头都指向同一个未求值的末次 NextPC | `0xfefff8` 仍可用。读取后继才失败，跳过后继无需成功读它 |

[Addresses](../src/Target/Image/Address.vt#L17) 交出当前值和共享尾串。需要下一项时，[MorePC](../src/Target/Image/Address.vt#L19) 先识别末包，其他情况沿用 [NextPC](../src/Target/Image/Address.vt#L25) 三个分支。即使隔着许多未读地址，取一次尾串只需处理相邻的一次推进。包号位串可能比页序列先用尽。[WordAt](../src/Target/Image/Address.vt#L30) 要求 19 位字位置，[FileSize](../src/Target/Image/Stream.vt#L17) 只要三个八位组。页号 32 仍能给出长度和虚拟地址的字节部分，不能提前要求 WordAt 成功。

[MarkRows](../src/Target/Image/Relocation.vt#L28) 保存半包位、固定包推进后的地址串和待检查的块长。设前缀已越过 f 个固定包、每块有效长度为 8dᵢ 字节。在原来读取地址的位置，[SkipPackets](../src/Target/Image/Relocation.vt#L21) 从第 f 项起再走 Σdᵢ 步。固定步和块长的次序只在地址值上可交换。任何超出末包的步都指向同一失败。读完块长之前不取那次失败，因此即使先有越界、后有坏块，也仍先报坏块。

| 输入 | 消费的位置 | 仍留给读者的工作 |
|---|---|---|
| Label | 不推进 | 保存当前位置与半包位。查到标签后才取字地址 |
| 第一个字、第二个字 | 第一个只换半包位，第二个才取尾串 | [AtWord](../src/Target/Image/Relocation.vt#L45) 只给相对边留下原字位置，其他字丢弃它 |
| Pointer、Extent、Entry | 各取一个尾串 | 不读取指针键、文件大小或入口地址 |
| Data | 不立即读取原串 | [DataPackets](../src/Target/Image/Relocation.vt#L16) 从最近一块起，每八项给一步，块尾给零步。零步让空块交出一个头，不递归索要前块的结果。只检查长度，不读字节 |
| 结束 | 仍只接受整包 | GatePackets 丢弃终点，StateBytes 在取文件大小时才用 [AdvanceData](../src/Target/Image/Relocation.vt#L20)。流程序把同一份起点交给两种布局 |

[R5 的 Measure](https://github.com/anreonyr/Verto/blob/93876bf78ecf08065ed742084dfd3acc44f8c3bb/document/experiment/compiler-r6/src/Target/Image/Address.vt#L45-L64) 只有普通包分支要求当前 PC 非空。[OffsetPC](../src/Target/Image/Address.vt#L58) 先把同一组块长挂在各候选位置的头部，跳过位置只需尾串。[MeasureRows](../src/Target/Image/Address.vt#L61) 依旧先看操作，再按原分支决定是否读头。

- Label 保存当前 Virtual，不推进。Recur 和融合的 Store、Recur 保存第二个字，Reloc 保存第一个字，均前进一包。保存位置时不读字地址。
- PairFrom 的字面量、TestWord 和 Literal 跳过两包。名字解析和后续操作的失败仍可先于地址越界。
- 普通包读当前头。此时块长和地址已确定，可以直接用 MorePC 从这个值继续。若用原串的尾部继续，保留的标签或重排起点会使整段后继仍可达。空尾仅交出终点，读取留给消费者。
- [LayoutCode](../src/Target/Image/Stream.vt#L29) 先看终点的高位。超出短跳范围时，用原起点重新放置 Widen 的输出。两次都没有修改标签已保存的位置。

这个推导以 Origin 及其合法尾串为前提。任意注入一个自身会失败的复位串，不能据此保证推进外形时也安全。[回归与反例](Verification.md#位置推进复验) 还覆盖未被读取的越界、损坏的 Data 和宽跳重排。[资源实测](Costs.md#位置推进的同输入对照) 区分了共享同一位置和重复走块长所需的成本。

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

检查程序 [modules.py](../tools/modules.py) 比对 95 个模块、1,438 个名字、来源行、清单次序和 RunStream 可达的 235 个名字。它还在通用辅助函数中藏入一次 Pinned 调用，确认依赖审计会失败。[review.py](../tools/review.py) 复核文档位置、发行哈希、逐代资源、分配指令、共享轨迹与验收表。对名称含义、末次读取、发布顺序和边界的判断来自上述代码走读，自动检查只验证能机械核实的部分。

## 再生和独立修改

[发布驱动](../tools/publish.sh) 只按清单搬运路径、NUL、完整模块、NUL。[Publish.vt](../tools/Publish.vt) 先组合外部名行，再输出带 `;; @source` 的原始正文。片段依赖同一名字表，完整编译单元经 v2 入口解析。位置表第一行的身份名按源模块追溯。编译单元有且只有一个维护来源。

[单文件对照](../logs/final/modules/publication/publication.json) 将发布输出直接接到编译器，同时从保存的单文件另编一次。只改 Main 内成功诊断 `OK` 为 `Changed`，两路都要得到相同的新 ELF 和可观测的新诊断。撤去覆盖后两路复现发行字节。[替换范围](../tests/impact.json) 在构建前列出允许修改的文件，[实际变化](../logs/final/modules/impacts.json) 记录逐项差异及越界负例。

# Verto Alpha 语义裁定

[Alpha 语言规范](Specification.md) · [第 8 稿](https://github.com/anreonyr/Verto/blob/df0f2cc4aa2158b2d670180a55b62da419549d8a/document/Decisions.md) · [跨层一致性审查](#consistency)

D01–D11 记录 Alpha 语义冻结时的取舍。下文区分 Core 直接给出的关系、源码和接口另行规定的行为，以及留给实现的选择。程序可依赖的行为以[规范条文](Specification.md#s1)为准。历史反例保留当时的实现和输出，供复查。

## 从 Core 能推出什么

[Rewrite.vt](../Compiler/Core/Rewrite.vt) 的 `Connect` 沿路径选择原有子树，或用同一输入分别构造两个子结果。`Join` 要求两边都匹配成功。`Step` 交叉使用两端的键，`Apply` 的两侧读同一对旧端点，各自把本端放在前面。第二侧不能读到第一侧刚构造的结果。

一个最小区分是 `Connect [[~], ~]` 得到 `[~]`，成功选中空树。无路可走时得到 `~`。前者有一个结果，后者没有。`Next` 遇到无下一步才交还当前对，不能仅因两次结构相同就停止。[独立模型](../test/runtime/core.py) 分别检查有限结果和持续替换的有限前缀。

[编译器入口](../Compiler/Main.vt) 用这组规则接合入口与程序。源语言还要选择词法、展开、候选顺序和观察规则。[模式匹配](../Compiler/Rule/Pattern.vt) 负责重复绑定的相等检查。由此有两个限制。

- 路径选取、从旧输入构造和成功包裹是可直接推导的关系。它们没有指定哪些源码符号应当表示这些关系。
- 只有先给出表示或展开规则，才能推出 D04–D08 中的部分结果。纯结构关系本身无法决定服务调用次数、失败时机或诊断。D01–D11 每项都还需要至少一条 Core 之外的前提。

## Alpha 裁定一览

| 条目 | 程序可以依赖 | 推导边界或实现自由 |
|---|---|---|
| [D01](#d1) | 拒绝裸数字，普通规则可解释数字文本 | Core 不指定计数、进制或补位 |
| [D02](#d2) | 字符为八位列表，字符串为字节列表 | 输入、字面量与构造共享结构比较 |
| [D03](#d3) | 字节低位在前，机器内容高位在前，保留引号边界 | 可按需提取字段，保持观察顺序 |
| [D04](#d4) | 局部绑定失配成功返回空树，求值失败传播 | Core 区分有无结果，隐式后备由展开规则给出 |
| [D05](#d5) | 完整 Cell 可拆解和重建，残缺标记树按普通树投影 | 选定公开形状后可由路径判断，标记的编码私有 |
| [D06](#d6) | 仅在需要时投影，普通树完整取叶，Cell 保留原 Form | 完整观察和先后次序须约定，分配与遍历实现可换 |
| [D07](#d7) | 构造按声明排列，接收者按列表结构匹配 | 词法签名和字段展开需约定，相等复用普通结构比较 |
| [D08](#d8) | 同组读旧绑定，目标互不重叠，保留部分按需观察 | 旧端点关系可复用，名称选哪条路径须约定 |
| [D09](#d9) | 入口必须有定义，平台在入口定义处选择一次 | 名称、默认值和查找次序属于工程和目标接口 |
| [D10](#d10) | 同一次调用跨候选共享，独立调用分别观察 | 匹配决定需求，服务协议规定交付时机 |
| [D11](#d11) | 资料未齐时请求相同，最终查询与完整编译分别判断 | 内部首错标记和消息排版可换 |

以下独立源码只写正文，运行时在最前面保留一个空行。D09 含拒绝对照，D11 是工程目标。

<a name="literals"></a>

## D01–D03 从同一棵树出发

第 3 稿记录了 [5411f9b 的行为](https://github.com/anreonyr/Verto/blob/c7ec4d9334d3a384427a20559ed16ea86be63f5e/document/Decisions.md#literals)。从第 4 稿起采用 [#50](https://github.com/anreonyr/Verto/pull/50) 的位串表示。两者不兼容。下面写法中的数字可能是源码中的字符、名称的一部分，或者本文说明位权所用的数学记号。

| 源码 | 第 3 稿 | 第 4 稿 |
|---|---|---|
| `5`、`05`、`-1` | 各自有独立身份 | 模式与替换体均拒绝 |
| `'5'` | 原子 53 | `(*.*.**..)` |
| `"5"` | 一项八位组列表 | 仍是同一棵树，现等于 `['5']` |
| `.`、`*` | 两个位原子 | 仍为两个不同原子 |
| `~` | 空树 | 仍为空树，与全零字节和单个位不同 |

[§3](Specification.md#s3) 已经给出了相等所需的条件。先规定源码展开到哪一棵树，相同结构中的相应叶子身份相同，普通模式就无法再区分它们的来源。Core 不决定 ASCII、位宽、位序或边界。以下三项分别确定哪些拼写合法、组成什么树、接口怎样解释它。

<a name="d1"></a>

## D01 是否需要数字原子

**区分拼写与数值。** `"05"` 有两个字节，`"5"` 只有一个。应用程序可以先匹配这两个输入，再选择是否把它们解释成同一个数。下面的程序输出 `NY`。

```verto
Main _ => [Same ["05", "5"], Same [Read "05", Read "5"]]
Read ['0' : xs] => Read xs
Read ['5'] => (*.*)
Same [x, x] => 'Y'
Same _ => 'N'
```

这个局部规则只处理带任意前导零的 5。更一般的 [Decimal 与 Hex](../test/machine/Numbers.vt) 把字母表和文本交给同一组规则，按进制累积位串。工程帧中的十进制长度仍是[协议文本](../Compiler/Project/Fragment.vt)，其解释不增加源码记号。

**Alpha 裁定。** [§4](Specification.md#s4) 与 [§5](Specification.md#s5) 拒绝裸数字及旧拼写，保留 `x5` 等名称。没有从数字原子到位串的隐式迁移。迁移时须先看用途。原字节输出改用八位列表，数值运算自行确定位宽与位权，文本保留引号。

<a name="d2"></a>

## D02 字符、字符串与位串

```verto
Main _ => [Read 'A', Read ['A'], Read "A", Read (*.....*.)]
Read (*.....*.) => 'a'
Read [(*.....*.)] => 'b'
Read _ => 'c'
```

程序输出 `abba`。能区分的是字节与包含该字节的列表。去掉 `"A"` 的外层列表会改变结果，把它换成 `['A']` 则不变。单个位也保留自己的结构。`(.)` 是原子，`[.]` 是一项列表，`'.'` 是一个八位列表。

**输入和输出。** 给下例输入一个 A，输出 Y。先拆开输入，再由普通替换重建首尾，最后用重复绑定和字面量比较。输入、静态常量、动态构造三种来源都遵循相同的比较规则。

```verto
Main [[a : rest]] => Same [[a : rest], 'A']
Same [x, x] => "Y"
Same _ => "N"
```

[输入与输出](../Process/Binding/Stream.vt)需要约定边界。外层必须是列表，每一项必须恰有八个位。`"A"`、`['A']`、`[(*.....*.)]` 可作为工程目录 A，也都可直接输出 A。`'A'` 单独用作输出会失败，因为它的首项是单个位。`~` 可成功交付零字节，`[~]` 不合法。工程目录还受路径约束。

**实现自由。** [共享八位列表](../Compiler/Runtime/Process.vt)和[名称分配](../Compiler/Target/Layout/Atoms.vt)可分别实现。预建 256 组普通分叉只节省构造成本，不能让动态构造的同形列表失配。验证输出先观察当前项，再按位观察并核对结尾。后续项失败时，本次写入不得泄漏已经验证的前缀。见[字节回归](../test/octets.py)。

<a name="d3"></a>

## D03 位序、字符集与机器字

**字符。** [单引号和双引号](../Compiler/Syntax/Token.vt) 都保留字节内的低位在前。单引号解释 [§5.3](Specification.md#s5) 列举的转义，双引号中的反斜杠保持原样。因此 `'\n'` 是一个字节，`"\n"` 是两个字节。源码字符使用 ASCII，流可以携带全部 256 种字节。

**机器字。** `'A'` 的第 1、7 位为 `*`。按字节约定读出 2⁰ + 2⁶，即 65。将同一树放入机器内容，按高位在前读出 2⁷ + 2¹，即 130。要写 65，可用 `(.*.....*)`。目标的内存字节序不改变普通列表的次序。

```verto
@Registers [a,b]
Main [#[*,.,x,y,z : _], out] => out { # => [x,y,z] }
Main [_, out] => out { # => [.] }
```

当 x5 的最高五位为 `*.*.*` 时，x6 得到 5。最高位为 `.` 时选第二行，写入 0。这个程序只要求前两位满足条件，后三位是普通捕获。把结果换成 `[z,y,x]` 会改变字段次序。

**为什么短串不能匹配整字？** [§21](Specification.md#s21) 将入站内容呈现为 64 位。写入时 `(*.*)` 左补零得到 5，但 3 项列表无法匹配 64 项列表。整字字面量、拆取位和重复绑定共享这个长度约束。只需结构时可以不读位置，前位失配时不能提前要求失败的尾部。已捕获的位仍属入站版本，后续改址不能让旧字段指向新内容。

[入站观察](../Compiler/Evaluation/Specialization.vt)与[字段组装](../Compiler/Machine/Content.vt)可以把连续位合并为一次比较或提取。是否物化分叉、是否采用掩码或移位留给实现。[机器回归](../test/machine/bitstrings.py) 检查整字、逐位、后缀、重排、延迟失败、读取顺序和跨阶段改址。


<a name="d4"></a>

## D04 局部绑定不匹配

**区分三种结果。** 普通候选失配继续尝试下一行。局部 `<-` 的模式不成立使该局部计算成功返回 `~`。已选中的替换体求值失败仍向外传播。

```verto
Main x => Select x
Select [a : rest] =>
    [b] <- rest
    Fault b
Select _ => ['N']
Fault ~ => ['F']
```

| 输入 | 结果 | 原因 |
| --- | --- | --- |
| 空 | 成功输出 N | 第一候选不配 |
| A | 成功输出零字节 | rest 为空，局部形状不配 |
| AB | 失败，无输出 | 已选中，Fault 的候选耗尽 |
| ABC | 成功输出零字节 | rest 有两项，局部形状不配 |

**Core 能给出的区别。** [Connect](../Compiler/Core/Rewrite.vt) 成功选中空树得到 `[~]`，选不到得到 `~`。所以可以区分成功的空值与没有结果。Core 没有规定哪一项源语言操作要把后者变成前者。

**展开后可以推出的行为。** [CaptureRow](../Compiler/Syntax/Scope.vt) 在当前绑定所在的局部表末尾补一行。上例的 Select 可以改写为以下显式候选，外层后备仍只处理空输入。

```verto
Select [a : rest] => rest
    [b] => Fault b
    _ => ~
Select _ => ['N']
```

去掉局部的 `_ => ~` 后，A 与 ABC 均因候选耗尽而失败。若在外层加后备，已选中的替换体也不会回退。把返回值交给 `Check ~ => "empty"`，可观察到局部失配和显式返回空树都能选中它。

**失败发生在什么位置？** 让 `[*, .]` 匹配 `[., Fault ~]`，首位失配，尾部保持悬置。改为 `[*, Fault ~]` 后必须观察第二项，失败向外传播。同样，`[x, x]` 匹配 `[., *]` 时比较正常结束且不等，属于失配。见 [binding-outcome](../test/runtime/syntax.py)。

**Alpha 裁定。** 保留这条后备语义。求值失败不能触发后备，也不能重试外层。手写的显式局部候选表仍在耗尽时失败。实现可以省掉实际的后备行，但必须保持这些差异。

[§12 局部规则与绑定](Specification.md#s12) · [§13 失败与终止](Specification.md#s13) · [现有对照](../test/runtime/syntax.py)

<a name="d5"></a>

## D05 Cell 的结构可见性

**现状。** 普通模式可以取出标记，交换两个字段后用普通分叉重构 Cell。以下程序输出 `BA`。

```verto
Main _ => See (Cell { 'A' 'B' })
See [tag, s : f] => Out [tag, f : s]
See _ => ['N']
Out (Cell { a b }) => [a, b]
Out _ => ['N']
```

**表示的选择。** [CellTokens](../Compiler/Syntax/Cell.vt) 将构造和普通 Cell 模式展开成 `[tag, site : form]`。[TreeAccessors](../Compiler/Structure/Cell.vt) 用同一形状取 Site。标记可以通过拆解取得，不能依赖编号。若仅以实现分配的特殊对象为 Cell，交换字段后重建的值就无法匹配 Out。

**给定表示后。** 两条通往 Site 和 Form 的路径共用第一步，先取根的尾部，再分别取首部与尾部。根为分叉且首部是原标记，只能证明第一步可走。还需尾部本身为分叉。确认这个分叉不要求它的两个子树已经求值。按 §3，使用同一标记和相同字段重建的树与原树相等。

**Alpha 裁定。** 支持普通模式拆解完整 Cell，允许传递原标记并按上述形状重建。比如把这个 Cell 装入单元素列表再取外层 Form，得到的叶序依次包含标记、A 的八个位和 B 的八个位。直接投影该 Cell 则遵循 D06。标记没有可依赖的数字编码，不能据此推断内存布局。

**最小反例。** 以下程序应输出 Y。它使用刚从 Cell 取出的标记构造单元素列表，普通树投影只有一片叶，恰为该标记。

```verto
Main _ => Tag (Cell { ~ ~ })
Tag [t : _] => Check [# [t], t]
Check [x, x] => "Y"
Check _ => "N"
```

| 用 t 重建的输入 | 是否有 Site | 要求 Form 时 |
|---|---|---|
| `[t]` | 无 | 单叶 t |
| `[t : *]` | 无 | 两叶列表 `[t, *]` |
| `[t, ~]` | 有，值为 `~` | 空树 |
| `[t : Deferred ~]`，其中 `Deferred ~ => [Fault ~ : 'A']` | 有，取值可能失败 | 得到 A，无需执行 Site 中的 Fault |
| `[t : Fault ~]`，其中 `Fault [_] => ~` | 判定时失败 | 必须传播同一次失败 |

**实现修正。** 基线 [ca0d498 的 StoredForm](https://github.com/anreonyr/Verto/blob/ca0d4987c4edc7c5610c0d7838886a7f63bc6474/Compiler/Evaluation/Projection.vt) 只检查根和标记便直接取尾部的尾部。Linux x64 上，单元素列表和仍待求值的合法尾部均会异常退出。[运行期投影](../Compiler/Evaluation/Projection.vt) 现与 [ProjectValue](../Compiler/Rule/Pattern.vt) 和 [TargetView](../Compiler/Evaluation/Specialization.vt) 一样先确认第二个分叉。尾部为空或原子时对原树取叶。仅判定这一外形时不观察 Site 内容，失败也不转入后备。见 [cell-boundary](../test/runtime/syntax.py)。

[§2 递归结构](Specification.md#s2) · [§15 Cell 与投影](Specification.md#s15) · [构造](../Compiler/Syntax/Cell.vt) · [匹配](../Compiler/Rule/Pattern.vt)

<a name="d6"></a>

## D06 普通树 Form 的观察范围

**现状。** 当普通树的 Form 被要求时，先完成全树的叶序观察。Cell 的 Form 则直接保留存入的树。

```verto
Main ['T'] =>
    t <- ['A', 'B', Fault ~]
    First (#t)
Main ['C'] =>
    t <- ['A', 'B', Fault ~]
    c <- Cell { ~ t }
    First (#c)
First [x : _] => [x]
Fault [_] => ~
```

输入 T 时失败，输入 C 时输出 `A`。另有一个重要对照，`Test #x => ['Y']` 若完全不使用 x，不得仅为绑定 x 而观察原树。

**Core 的边界。** 路径可以选中单一子树，不要求访问兄弟。[LeavesOf 与 Normal](../Compiler/Evaluation/Observation.vt) 另行约定先首后尾、略过空树，再将零叶、一叶、多叶分别整理为空树、原子、列表。要确认只有一片叶，需要排除其余叶子。看到第二片叶时已知结果为列表，继续观察余下部分是独立的语义选择。

**用服务观察范围。** [服务回归](../test/ports.py) 只匹配投影结果的首项。put 写出字节并返回空树。下表中的 A、B、S 是实际可见的输出。

| 要求的 Form | 外部结果 | 原因 |
|---|---|---|
| `# [., *, put ['A'], put ['B']]` | AB | 已有两片叶，仍按序完成后续观察 |
| `# (Cell { (put ['S']) [put ['A'], put ['B']] })` | A | 保留存入的列表，只要求首项为 `~`，未要求 Site 和第二项 |
| `# [., *, put ['A'], Missing ~, put ['B']]` | A 后失败 | 已完成的 A 保留，失败后不再请求 B |

普通树的完整观察只在要求投影时发生。若绕过投影，仅拆开原树取首项，不需要先完成兄弟。若把 Cell 嵌入一个普通外层列表再取外层 Form，整棵树按普通分叉遍历，包含标记，不能递归替换成各内层 Cell 的 Form。

**Alpha 裁定。** 保持 T 失败、C 成功。普通树的 Form 一旦被要求就完成全部叶序观察，零叶返回空树，单叶返回该原子，多叶返回列表。Cell 取出存入的 Form 后按使用处的需要继续观察。只绑定而不用的投影不因此触发求值。允许消除中间列表，条件是保持失败、持续计算和效果顺序。

[§14 观察](Specification.md#s14) · [§15 Cell 与投影](Specification.md#s15) · [完整观察](../Compiler/Evaluation/Observation.vt) · [未使用的投影](../test/runtime/syntax.py)

<a name="consistency"></a>

### 跨层一致性审查

**投影在何时发生？** [第 7 稿的 MatchValue](https://github.com/anreonyr/Verto/blob/e401baf3b99e29906212437e1523b70c1438e482/Compiler/Rule/Pattern.vt) 把模式交给 ProjectValue。后者为了判断输入是不是 Cell，先要求了输入的根。以下程序在选择平台时就失败了。

```verto
Platform ~ => Ignore Fault ~
Ignore #x => ~
Fault [_] => ~
Main _ => "K"
```

按 [§8.1](Specification.md#s8) 和 [§15.4](Specification.md#s15)，这里 x 首次出现，既没有结构测试也没有后续使用。改为让 [MatchValue](../Compiler/Rule/Pattern.vt) 把尚未求值的投影交给内部模式，结果与 [TargetMatch](../Compiler/Evaluation/Specialization.vt) 和运行期相同。程序选定字节流，输出 K。把 `#x` 换成 `#_` 仍输出 K。换成 `#~` 需要判断投影是否为空，换成 `&x` 需要确认完整 Cell，二者都会在平台求值时失败。

[四种上下文的回归](../test/project.py) 保持 Test、Probe 和 Fault 的规则不变。下表选取其中两组。成功列只绑定投影，失败列要求检查空树。两列传入的都是 `Fault ~`。

| 要求 Test 结果的位置 | `#x` 未使用 | `#~` |
|---|---|---|
| 字节流的 Main | 输出 Y | 运行失败，无输出 |
| Platform 的替换体 | 选定字节流，输出 Y | 无法取得平台结果 |
| 工程的 Build | 请求 A/Body.vt | 发出请求前失败 |
| 机器状态的写入内容 | x5 得到 1 | 编译拒绝，平台查询 E08 |

一致性约束的是同一需求下的求值。哪一步提出需求、如何对外报告失败，由各接口规定。比如 [D11](#d11) 的平台查询可以在镜像尚未得到时结束。

**绑定属于谁？** 下例输出 Y。外层 Form 是单元素列表，内部 Cell 的 Form 是 `"K"`。因此 x 绑定到 `"K"`，而 `?x` 仍能指向同名规则。

```verto
Main _ => Read (Cell { ~ [Cell { ~ "K" }] })
Read #[#x] => Equal [x, "K"]
Equal [v, v] => "Y"
Equal _ => "N"
x _ => "X"
```

第 7 稿输出 N。它记录了外层投影，内层 x 没有进入模式的绑定表，替换体于是读到了同名规则。移除末行后，旧实现还会把 x 当成未解析引用。现在 [ReadAttach](../Compiler/Rule/Binding.vt) 对 `#` 和 `::` 各取一个完整模式，绑定索引、[局部捕获](../Compiler/Rule/Local.vt)和[替换体需要的位置](../Compiler/Rule/Projection.vt)都递归进入投影。源码和字段访问器只构造一种 Form 投影，旧的位置模式及其单独的重复绑定检查已移除。

**观察和更新的边界。** [嵌套投影回归](../test/runtime/syntax.py) 在 `#[w :: [a, _]]` 匹配后更新 w 的 a，仍保留未命名的第二项。若整体标签位于投影外，不能通过内层绑定反向更新原树，见 [D08](#d8)。[服务回归](../test/ports.py) 把写入 A 的调用放在外层 Form 的列表中。使用 `#[#x]` 而不读取 x 时仅写出 B，改成 `#[#~]` 后先写 A 再写 B。这里复用 [D10](#d10) 的观察约定。

<a name="d7"></a>

## D07 模板的结构身份

**现状。** 下例按声明顺序形成普通列表，输出 `AB`。

```verto
Main _ => Out (Box { b => 'B', a => 'A' })
@Box [a, b]
    Put => $
Out [x, y] => [x, y]
Out _ => ['N']
```

**从构造到匹配。** [FieldNames 和 Receiver](../Compiler/Syntax/Declaration.vt) 确定声明次序和方法模式。[FillSlots](../Compiler/Syntax/Update.vt) 依声明取出每一项，剩余或缺失的字段都会被拒绝。这里规定了从源码到树的映射。若构造时额外附上模板名，普通列表模式将得到不同结果，Core 本身不能排除这种设计。选定不附加模板名的展开后，按 §3 比较即可。

以下程序输出 `YYBA`。前两项分别比较另一模板构造的值和普通列表。后两项来自对另一模板的值调用 Pair 的方法。

```verto
Main _ =>
    p <- Pair { b => 'B', a => 'A' }
    q <- Other { x => 'A', y => 'B' }
    [Same [p, q], Same [p, "AB"] : q -> Turn]
@Pair [a, b]
    Turn => [b, a]
@Other [x, y]
    Keep => $
Same [u, u] => 'Y'
Same _ => 'N'
```

**签名和接收者分开检查。** [ProvideTree](../Compiler/Syntax/Tree.vt) 根据方法签名组织输入。`xs -> Matches key` 和直接调用 `Matches [xs, key]` 传入相同的树。接收者先绑定字段，下面的第一个候选让显式参数与旧字段 a 相等。输入 AAB 输出 B，BAB 输出 N。输入 AA 只有一个接收者字段，两个候选都不成立。删除调用处的 key 则在编译时被拒绝。

```verto
Main [key : xs] => xs -> Matches key
@Pair [a, b]
    Matches a => [b]
    Matches _ => "N"
```

模板声明可以影响源码解析和入口选择，例如 [D09](#d9) 的 `@Registers`。这种作用不要求运行时的值携带模板身份。

**Alpha 裁定。** 模板确定构造次序和方法的接收者绑定。不同模板构造的值只要结构和各项身份相同就相等。字段缺失、重复或未知仍在构造时拒绝。字段查找和方法展开方式留给实现。

[§17 模板](Specification.md#s17) · [模板声明](../Compiler/Syntax/Declaration.vt) · [按声明顺序构造](../Compiler/Syntax/Update.vt)

<a name="d8"></a>

## D08 更新目标的结构要求

**现状。** §16.5 的完整覆盖只要求目标绑定存在。在局部更新中，保留部分也可以来自普通树投影。下例输入 X 时输出 `AX`。

```verto
Main [x] => See (x { & => 'A' })
See (Cell { s f }) => [s, f]
```

这里 x 是八位列表。新 Site 为 A，保留的 Form 是普通树 x 的投影。在另一个方向，若更新仅替换 Form，保留 Site 就会要求原目标具有可取得的 Site。

**哪些信息来自 Core？** [Apply 与 Connect](../Compiler/Core/Rewrite.vt) 的两个结果位置都从同一对旧端点出发。将一次联合更新展开成从旧绑定构造新树后，`a => b, b => a` 就是互取原来的两项。对输入 AB，任一子句次序都得到 BA。若第一项先改写了第二项随后要读的绑定，就会得到 BB 或 AA。选择哪些右式同属一组、名字对应哪个位置，仍须由源语言决定。

**哪些信息来自更新展开？** [PatchTable](../Compiler/Syntax/Update.vt) 在同一个旧环境中解释各个右式。对未覆盖的部分，[PatchForm](../Compiler/Syntax/Update.vt) 保留相应的投影。全覆盖仍由 [ReadResolve](../Compiler/Rule/Binding.vt) 确认目标绑定，覆盖本身不读取旧值。

| 更新 | 需要的旧信息 |
|---|---|
| 只改 `&` | 需要保留内容时按 D06 取得旧 Form，普通树也可以 |
| 只改 `#` | 需要保留位置时取得旧 Site，普通八位列表没有 Site |
| 两者全改 | 检查目标绑定，覆盖本身不读取任一旧字段 |

**同名模板和局部绑定怎样选择？** [冻结提交](https://github.com/anreonyr/Verto/tree/1ab5c936dbbeab6d8d307edac60c6964b9ee36fe) 在建立局部绑定表之前查询模板。下例输入 AB 时，添加最后一行就让输出从 BA 变成 AB。

```verto
Main xs => Turn (Cell { ~ xs })
Turn #(w :: [a, b]) => w { a => b, b => a }
@w [b, a]
```

[NamedEdit](../Compiler/Syntax/Update.vt) 现在保留名称和子句，等当前候选的绑定可见时再分辨更新和构造。例中的 w 绑定到投影结果，按旧绑定交换两项，有无同名模板都输出 BA。更新目标缺失或相互重叠时仍拒绝。没有局部 w 时，才由模板决定字段次序。

**哪些写法保留同一位置？** [CellSlots](../Compiler/Syntax/Cell.vt) 读到前缀后继续取得完整的首字段，保留其余输入给第二个字段。连续的整体标签不移动位置。[Update](../Compiler/Rule/Replacement.vt) 从任一标签进入同一分叉时，都能沿其内部路径更新。遇到 Form 投影须停下，因为原位置与投影结果可以有不同的分叉结构。见[正例和拒绝对照](../test/runtime/syntax.py)。

**一个名字指向哪一处？** `[x, x]` 第一处绑定，第二处检查相等。输入的同一性约束不会自动把两个位置连成一个可变位置。沿整体别名内部的可更新路径，按先首后尾确定第一个目标。单独给某一处加标签可明确指定该处。比如 `w :: [first :: x, x]` 中，第一项由 first 指定，x 可以指定第二项。若只有 `#x`，取叶后无法唯一恢复原树，故不能据此把 x 当作原树的更新位置。

以下程序输入 A 输出 BA。去掉外层 Out，可以看到更新结果是 `[['B'], 'A']`。

```verto
Main [a] => Out (Edit [[a], a])
Edit w :: [part :: [x], x] => w { x => 'B' }
Out [[a], b] => [a, b]
```

| 对上例的改动 | 结果 | 理由 |
|---|---|---|
| 只更新 `part => ['C']` | CA | 覆盖整个第一项 |
| 同时更新 part 和 x | 编译拒绝 | x 的目标位于 part 内部 |
| 对调上述两个子句 | 编译拒绝 | 目标关系不变 |
| 把输入和模式改为 `[a, [a]]` 与 `[x, part :: [x]]`，相应改写 Out | 两种子句次序均输出 BC | x 已在第一项找到，目标互不重叠 |

**修正。** [第 5 稿](https://github.com/anreonyr/Verto/blob/b9bd4b44ce78a58c367a68113cb6d7e62d22a3c6/Compiler/Rule/Replacement.vt) 遇到 part 的整体替换会跳过内部模式，导致另一项更新被移到后面的同名位置，错误输出 CB。[Edit 与 WholeEdit](../Compiler/Rule/Replacement.vt) 现在仍用同一套模式路径检查尚未处理的目标。检查只看模式，不读取被覆盖的旧值。编译期即可拒绝冲突，包括未被调用的规则。

**观察次序。** [服务对照](../test/ports.py) 用 `Box { b => put "Y", a => put "X" }` 构造接收者。按 a、b 要求两项时输出 XY，交换两项后输出 YX。将旧 a 同时用于两个字段时只输出一次 X。若同时覆盖为 `b => send "B", a => send "A"`，只要求 a 输出 A，按 a、b 要求输出 AB，反过来输出 BA。被丢弃的 X、Y 均不执行。

**Alpha 裁定。** 同组右式只见旧绑定，每个目标独立确定，整体与内部路径不得重叠。只替换普通树的 Form 后，若只读新 Form 可以成功，若还要求旧 Site 就失败。实现可选择复制或原位更新，必须保存仍可观察的旧版本和共享关系。

[§16 更新](Specification.md#s16) · [局部和完整覆盖](../Compiler/Syntax/Update.vt) · [词法检查回归](../test/runtime/syntax.py)

<a name="d9"></a>

## D09 入口与特殊名称

**如何得到入口？** [Standalone](../Compiler/Main.vt) 给出 `Main` 这个键。[工程的 LocateEntry](../Compiler/Project/Publication.vt) 沿公开引用找到实际规则头，同时保留该组的定义环境。改名保留身份。Core 的接合可以传递选定的端点，但不能决定根实例、入口拼写或哪些名字具有接口用途。

**如何选择平台？** [BoundHead](../Compiler/Rule/Binding.vt) 只接受规则头。[ImplicitEntry](../Compiler/Syntax/Declaration.vt) 从本地 `@Registers` 生成字段数信息。[ProgramImage](../Compiler/Compilation/Program.vt) 将平台、字段数和映射交给 [PlatformChoice](../Compiler/Target/ABI/Platform.vt)，只有所选分支需要相应信息。

```verto
Main _ => ['A']
@Registers [x]
    Show => [x]
```

以上程序因默认选择机器状态入口而被拒绝。显式加入 `Platform ~ => ~` 后输出 A。仅声明一个同名普通身份不会使它成为规则。

**能否省略入口？** 下例的驱动只需要输出服务。

```verto
Platform ~ => Step
Step [_, _, put : _] => put "A"
```

[第 6 稿](https://github.com/anreonyr/Verto/blob/e244809af15de54e510f5122dde9b7ce25f35552/Process/Binding/Connect.vt) 在 Linux x64 上编译成功，运行输出 A。原因是 [Wrap](../Process/Binding/Connect.vt) 用新规则作为可达性分析的起点，原来的 `Main` 只作为实参传递。驱动不观察它时，[可达性分析](../Compiler/Compilation/Loop.vt) 可以把没有定义的名字当作普通数据。

Alpha 统一要求入口有定义。现在确认驱动后，Wrap 对原入口复用 [Definition](../Compiler/Rule/Candidate.vt) 的规则头查找。上例、仅在首行写 `Main`、仅增加 `Tag _ => !Main` 都被拒绝。添加 `Main [_] => ~` 后输出 A。换成 `Main _ => Fault ~` 并定义 `Fault [_] => ~` 也输出 A，说明检查没有实际调用入口。

**哪一处的环境？** [工程对照](../test/project.py) 让 A 的 Start 经 B 的 Go 指向 C 的 Run。C 把 D 的 Select 导入为 Platform，Select 选出 D 的 Step。A 与 D 各自的 Platform 都返回非法结果，C 还有 `@Registers`。实际由 Step 调用 C 的 Run，将 X 变为 XX。这个结果同时排除了从根实例选择平台、从驱动重新选择平台以及先采用默认寄存器三种解释。

**Alpha 裁定。** 独立文件保留 `Main` 约定，工程使用指定入口。即使经过再导出，也在入口定义处查找以下绑定。

1. 先找可调用的 `Platform`。以空树求值后，`~` 选默认字节流，合法的单项或三项描述选状态接口，已定义的规则名选具名驱动。旧的 `[~, ~]` 拒绝，平台诊断为 E01。不能把非法结果当成缺省。
2. 没有该规则时才看 `@Registers` 的字段数，再没有则用默认字节流。
3. 状态映射按 `Access`、`Location`、目标默认解释的顺序选择。选定规则后，某次访问失配不能改用下一种映射。

这些拼写只在对应接口中有特定用途。查找表、寄存器分配和入口机器码可变。[#49 的回归](../test/definitions.py) 覆盖不同名称共享同一实现地址的情形，不能据此把两个名称当作同一身份。

[§20 入口](Specification.md#s20) · [状态映射](../Compiler/Machine/Access.vt) · [定义环境回归](../test/project.py) · [名称身份回归](../test/definitions.py)

<a name="d10"></a>

## D10 外部交互的共享与顺序

**推导。** [#47](https://github.com/anreonyr/Verto/pull/47) 的 [Wrap](../Process/Binding/Connect.vt) 把入口与九个服务名称交给选定的规则。[服务行](../Process/Binding/Calls.vt) 按普通规则参与匹配，实际传输由宿主完成。只看纯计算结果，两次引用与两次独立计算可能无法区分。换成写入，一次与两次的差异立即可见。因此要单独规定共享的单位。

```verto
Platform ~ => Step
Main bytes => bytes
Step [_, _, put : _] => Twice [put ['Q']]
Twice [x] => After [x, x]
After [~, next] => next
```

在原生 x64 上无参数运行，输出一个 Q。`After` 要求第一项为 `~`，然后交付第二项。下面每行只替换 Step 的右式。

| 右式 | 输出 | 退出 | 观察理由 |
|---|---|---|---|
| `After [put ['Q'], put ['Q']]` | QQ | 0 | 两个独立调用，即使实参相同也各完成一次 |
| `[put ['P']]` | 无 | 0 | 驱动返回的分叉不被自动遍历 |
| `put ['A' : After [put ['B'], ['C']]]` | BAC | 0 | 外层校验尾部时先完成内层写入 |
| `put ['A' : Twice ~]` | 无 | 1 | 本次输出尚未通过完整校验 |
| `After [put ['A'], Twice ~]` | A | 1 | 前一次输出已经完成 |

**候选失配会撤销观察吗？** 下例输出 AB。

```verto
Platform ~ => Step
Main x => x
Step [_, _, put : _] => Check [put "A", put]
Check [[_], _] => ~
Check [~, p] => p "B"
```

为判断第一项是否为单元素列表，第一条 Check 要求写入 A，取得空树后失配。下一条 Check 在同一输入上看见已取得的空树，继而输出 B。若重做调用会得到 AAB。把第一条换成 `Check [~, _] => Missing ~` 并定义 `Missing [_] => ~`，则只输出 A 并退出 1。此时已选中替换体，失败按 §13.3 传播。

[ForceDelay 与 ShareValue](../Compiler/Runtime/Delay.vt) 把一次未完成应用的结果留给后续观察。[Share](../Compiler/Evaluation/Sharing.vt) 还允许合并相同的机器代码。代码地址相同不代表只执行一次。让两个独立的 `put "Q"` 通过重复变量比较，或从同一条 `Send p => p "Q"` 分别调用两次，均得到 QQ。

**什么时候可以写出？** [ValidateBytes](../Process/Binding/Stream.vt) 先观察完整字节列表，再由 SendOutput 传输。本次校验中的独立调用可以先交付。把上表 BAC 一行的 `['C']` 改成 `Twice ~`，内层 B 已交付，外层尾部失败，最终只输出 B 并退出 1。一次写入的完整校验不能保证宿主的多次传输可以共同撤销。

**Alpha 裁定。** 同一次被要求的服务应用只执行一次，后续引用共享结果。两个分别被要求的应用不能仅凭结构相等合并。没有被要求的子项不发起请求。可观察的先后由匹配需求与具体接口的确认点决定，不能由源码排版推断整棵树的执行顺序。单次输出先验证全部字节，再传输，短写只继续尚未交付的后缀。已完成的独立输出不会因后续失败撤回。

若程序要在等待输入前交付提示符，应先匹配写入的完成结果，再要求输入。默认字节流先读至输入结束，无法提供这一顺序。

服务列表及顺序属于当前 [Process 绑定](Targets.md#服务边界)。`S`、`R`、`X` 等请求字节属于 [Process.Run](../Process/Adapter.vt) 的协议。缓存槽、缓冲区大小、重定位、实际系统调用次数由实现决定，仍须遵守协议的完成与失败边界。RV64I 只承诺字节流。

[§14 观察](Specification.md#s14) · [§22 字节流与服务](Specification.md#s22) · [共享与嵌套输出](../test/ports.py) · [短传输](../test/service.py)

<a name="d11"></a>

## D11 诊断兼容性

**现状。** 以下工程同时含有非法共享名称和重复导出。

```verto
Build ~ => ["A", "Run", [
    ["A", "A", [["Body.vt"], "1abc", ~, "Run Run"], ~]
]]
```

**先观察什么？** [Gathered 与 NextStep](../Compiler/Project/Request.vt) 在缺描述时先请求描述，再收集缺失源码，之后才处理待运行的生成器。嵌套生成器先补齐自身的输入。两种请求共用这个过程。把上例改成下表四组，普通编译和平台查询均先请求 `A/Body.vt`。提供 `Run x => x` 后结果如下。

| 共享名 | 导出 | 普通编译 | 平台查询 | 两种请求的插桩首错 |
|---|---|---|---|---|
| 无 | Run | 成功 | OK | 无 |
| 1abc | Run | 拒绝 | 失败，无文本 | `1` |
| 无 | Run Run | 拒绝 | 失败，无文本 | `R` |
| 1abc | Run Run | 拒绝 | 失败，无文本 | `1` |

本例有本地声明，且没有导入。只有一个共享名时，[CheckAliases](../Compiler/Rule/Binding.vt) 在检查重复导出之前先要求该名称的拼写。合入 #50 之前双错的内部标记为 `b`，移除数字词法后为 `1`。外部请求和最终拒绝保持一致。普通编译器不会将这个标记交给用户。

**为什么查询可以成功而编译失败？** [CompilePacket](../Compiler/Main.vt) 的两个使用处要求不同。Build 要交付整个镜像。Explanation 看到成功标记便可返回 `OK`，无需遍历尚未要求的代码。另有两种情况，一种已得到平台错误类别，另一种在得到平台结果前就失败了。

| 独立源码对照 | 普通编译 | 平台查询 |
|---|---|---|
| `Main x => Missing x` | 拒绝 | OK |
| 恒等入口，平台返回 `[~, ~]` | 拒绝 | E01 |
| [同批向 x5 写入不同内容](Platform.md#失败与诊断) | 拒绝 | E04 |
| `Platform ~ => Fault ~`，Fault 仅定义 `Fault [_] => ~`，入口为恒等 | 拒绝 | 失败，无文本 |

**推导。** 无法取得结果和取得空树在 Core 中已经可区分。哪个文件先被请求由工程规则决定，先检查哪一个拼写取决于实际观察顺序。把失败解释成某一段文字、首错编号或源码坐标则需要另外的诊断协议。

**Alpha 裁定。**

- 保留本例的文件请求、最终拒绝与无有效载荷。资料未齐时，两种模式须保持文件批次、顺序及生成器请求一致。不能为了收集错误而额外求值未观察的树或触发新服务。
- 当前平台诊断通道保留 `OK` 与已有 E 类别的含义，详见[平台诊断](Platform.md#失败与诊断)。`OK` 仅说明该次规划未报告平台错误。不能把平台查询当作完整语法和名称检查。
- 用单错和双错对照检查先后关系。没有外部差别的内部标记、堆地址、消息排版与多个静态错误的完整排序不进入语言兼容承诺。若改变检查顺序会改变外部请求或必要观察，则必须保留原顺序。普通源码定位仍由 [#32](https://github.com/anreonyr/Verto/issues/32) 跟进。

[§19 工程](Specification.md#s19) · [§23 实现自由度](Specification.md#s23) · [请求回归](../test/project.py) · [插桩](../test/native.py)

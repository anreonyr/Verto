# Verto Alpha 语义审议

> 本稿按待审的 [#50](https://github.com/anreonyr/Verto/pull/50) 编写。复验示例请使用下方列出的实现提交及其配套种子。当前主线仍接受数字原子，字符与字节流也沿用旧表示。

[规范草案·第 4 稿](Specification.md) · 对照 [5411f9b](https://github.com/anreonyr/Verto/tree/5411f9b47eb92ba0a67c50a1c08ef0440cca75e3) · [实现 #50 · b272c79](https://github.com/anreonyr/Verto/tree/b272c79c1b5c3801110b58a07aaefdf133341c75) · D01–D11

这份提案回答两个不同的问题。换一种实现，程序还能观察到什么？更换语言约定，即使保留相同的 Core，结果又会怎样？下文的 Alpha 建议适用于这一版的程序，尚未承诺 1.0 兼容。

## 从 Core 能推出什么

[Rewrite.vt](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Core/Rewrite.vt) 的 `Connect` 沿路径选择原有子树，或用同一输入分别构造两个子结果。`Join` 要求两边都匹配成功。`Step` 交叉使用两端的键，`Apply` 的两侧读同一对旧端点，各自把本端放在前面。第二侧不能读到第一侧刚构造的结果。

一个最小区分是 `Connect [[~], ~]` 得到 `[~]`，成功选中空树。无路可走时得到 `~`。前者有一个结果，后者没有。`Next` 遇到无下一步才交还当前对，不能仅因两次结构相同就停止。[独立模型](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/core.py) 分别检查有限结果和持续替换的有限前缀。

[编译器入口](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Main.vt) 用这组规则接合入口与程序。源语言还要选择词法、展开、候选顺序和观察规则。[模式匹配](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Rule/Pattern.vt) 负责重复绑定的相等检查。由此有两个限制。

- 路径选取、从旧输入构造和成功包裹是可直接推导的关系。它们没有指定哪些源码符号应当表示这些关系。
- 只有先给出表示或展开规则，才能推出 D04–D08 中的部分结果。纯结构关系本身无法决定服务调用次数、失败时机或诊断。D01–D11 每项都还需要至少一条 Core 之外的前提。

## Alpha 建议一览

| 条目 | 程序可以依赖 | 推导边界或实现自由 |
|---|---|---|
| [D01](#d1) | 拒绝裸数字，普通规则可解释数字文本 | Core 不指定计数、进制或补位 |
| [D02](#d2) | 字符为八位列表，字符串为字节列表 | 输入、字面量与构造共享结构比较 |
| [D03](#d3) | 字节低位在前，机器内容高位在前，保留引号边界 | 可按需提取字段，保持观察顺序 |
| [D04](#d4) | 局部形状失配返回空树，求值失败传播 | 隐式后备分支是语言选择 |
| [D05](#d5) | 完整 Cell 可拆解和重建 | 标记编号私有，残缺标记的投影待修 |
| [D06](#d6) | 普通树完整取叶，Cell 保留原 Form | 观察范围有语义，分配方式可换 |
| [D07](#d7) | 字段按声明排列，值无额外模板身份 | 由构造展开和结构比较共同决定 |
| [D08](#d8) | 同组读旧绑定，只按需观察保留部分 | 旧端点关系可复用，字段展开另定 |
| [D09](#d9) | 名称查找环境与入口选择顺序 | 属于工程和目标接口 |
| [D10](#d10) | 同一次调用共享，已完成的效果保留 | 属于观察规则与服务协议 |
| [D11](#d11) | 拒绝、外部请求和诊断通道分开验证 | 内部首错标记和消息排版可换 |

以下独立源码只写正文，运行时在最前面保留一个空行。D09 含拒绝对照，D11 是工程目标。

<a name="literals"></a>

## D01–D03 从同一棵树出发

第 3 稿记录了 [main 的行为](https://github.com/anreonyr/Verto/blob/c7ec4d9334d3a384427a20559ed16ea86be63f5e/document/Decisions.md#literals)。第 4 稿采用 [#50](https://github.com/anreonyr/Verto/pull/50) 的提案。两者不兼容。下面写法中的数字可能是源码中的字符、名称的一部分，或者本文说明位权所用的数学记号。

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

这个局部规则只处理带任意前导零的 5。更一般的 [Decimal 与 Hex](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/machine/Numbers.vt) 把字母表和文本交给同一组规则，按进制累积位串。工程帧中的十进制长度仍是[协议文本](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Project/Fragment.vt)，其解释不增加源码记号。

**Alpha 建议。** [§4](Specification.md#s4) 与 [§5](Specification.md#s5) 拒绝裸数字及旧拼写，保留 `x5` 等名称。没有从数字原子到位串的隐式迁移。迁移时须先看用途。原字节输出改用八位列表，数值运算自行确定位宽与位权，文本保留引号。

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

[输入与输出](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Process/Binding/Stream.vt)需要约定边界。外层必须是列表，每一项必须恰有八个位。`"A"`、`['A']`、`[(*.....*.)]` 可作为工程目录 A，也都可直接输出 A。`'A'` 单独用作输出会失败，因为它的首项是单个位。`~` 可成功交付零字节，`[~]` 不合法。工程目录还受路径约束。

**实现自由。** [共享八位列表](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Runtime/Process.vt)和[名称分配](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Target/Layout/Atoms.vt)可分别实现。预建 256 组普通分叉只节省构造成本，不能让动态构造的同形列表失配。验证输出先观察当前项，再按位观察并核对结尾。后续项失败时，本次写入不得泄漏已经验证的前缀。见[字节回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/octets.py)。

<a name="d3"></a>

## D03 位序、字符集与机器字

**字符。** [单引号和双引号](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Token.vt) 都保留字节内的低位在前。单引号解释 [§5.3](Specification.md#s5) 列举的转义，双引号中的反斜杠保持原样。因此 `'\n'` 是一个字节，`"\n"` 是两个字节。源码字符使用 ASCII，流可以携带全部 256 种字节。

**机器字。** `'A'` 的第 1、7 位为 `*`。按字节约定读出 2⁰ + 2⁶，即 65。将同一树放入机器内容，按高位在前读出 2⁷ + 2¹，即 130。要写 65，可用 `(.*.....*)`。目标的内存字节序不改变普通列表的次序。

```verto
@Registers [a,b]
Main [#[*,.,x,y,z : _], out] => out { # => [x,y,z] }
Main [_, out] => out { # => [.] }
```

当 x5 的最高五位为 `*.*.*` 时，x6 得到 5。最高位为 `.` 时选第二行，写入 0。这个程序只要求前两位满足条件，后三位是普通捕获。把结果换成 `[z,y,x]` 会改变字段次序。

**为什么短串不能匹配整字？** [§21](Specification.md#s21) 将入站内容呈现为 64 位。写入时 `(*.*)` 左补零得到 5，但 3 项列表无法匹配 64 项列表。整字字面量、拆取位和重复绑定共享这个长度约束。只需结构时可以不读位置，前位失配时不能提前要求失败的尾部。已捕获的位仍属入站版本，后续改址不能让旧字段指向新内容。

[入站观察](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Evaluation/Specialization.vt)与[字段组装](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Machine/Content.vt)可以把连续位合并为一次比较或提取。是否物化分叉、是否采用掩码或移位留给实现。[机器回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/machine/bitstrings.py) 检查整字、逐位、后缀、重排、延迟失败、读取顺序和跨阶段改址。


<a name="d4"></a>

## D04 局部绑定不匹配

**现状。** 局部 `<-` 的形状不匹配使该局部计算成功返回 `~`。已选中的替换体求值失败仍向外传播。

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

**推导。** [CaptureRow](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Scope.vt) 把绑定展开为局部候选，末尾补上忽略输入并返回空树的一行。于是失配选中后备行，后备行仍然成功。Core 能区分无结果和成功取得空树，却没有要求添加这行。删除它会把 A、ABC 改为失败。

**Alpha 建议。** 保留这条后备语义。求值失败不能触发后备，也不能重试外层。手写的显式局部候选表仍在耗尽时失败。实现可以省掉实际的后备行，但必须保持这些差异。

[§12 局部规则与绑定](Specification.md#s12) · [§13 失败与终止](Specification.md#s13) · [现有对照](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/syntax.py)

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

**推导。** [CellTokens](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Cell.vt) 选择 `[tag, site : form]` 这一展开。给定这个形状，普通路径即可取得 tag、site 和 form。没有任何路径规则规定必须有 tag，也没有规定它的编号。

**Alpha 建议。** 支持普通模式拆解完整 Cell，允许传递原标记并按上述形状重建。比如把这个 Cell 装入单元素列表再取外层 Form，得到的叶序依次包含标记、A 的八个位和 B 的八个位。直接投影该 Cell 则遵循 D06。标记没有可依赖的数字编码，不能据此推断内存布局。

**尚待修正。** 取出标记后单独构成 `[tag]`，它不满足完整的 Cell 模式。基线 Linux x64 上，对这样的残缺树取 Form 并要求结果时曾异常终止。[运行期投影](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Evaluation/Projection.vt) 与[模式](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Rule/Pattern.vt) 需要统一形状检查。建议不满足完整形状时沿用普通树投影，发布前需补实现和回归。本稿不把异常终止或该建议写成已兑现的行为。

[§2 递归结构](Specification.md#s2) · [§15 Cell 与投影](Specification.md#s15) · [构造](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Cell.vt) · [匹配](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Rule/Pattern.vt)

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

输入 T 时失败，输入 C 时输出 `A`。另有一个重要对照，`Test #x => ['Y']` 若完全不使用 x，可以不观察投影内容。

**推导。** [LeavesOf 与 Normal](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Evaluation/Observation.vt) 规定先首后尾，跳过空树。零叶、单叶和多叶的结果形状要求区分前三种情况，但看到第二片叶后已经知道是列表。此后仍要求尾部，来自完整观察约定。Core 的路径选择不要求读兄弟。

**Alpha 建议。** 保持 T 失败、C 成功。普通树的 Form 一旦被要求就完成全部叶序观察，零叶返回空树，单叶返回该原子，多叶返回列表。Cell 取出存入的 Form 后按使用处的需要继续观察。只绑定而不用的投影不因此触发求值。允许消除中间列表，条件是保持失败、持续计算和效果顺序。

[§14 观察](Specification.md#s14) · [§15 Cell 与投影](Specification.md#s15) · [完整观察](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Evaluation/Observation.vt) · [未使用的投影](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/syntax.py)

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

**推导。** [FillSlots](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Update.vt) 按声明逐项取出字段，构造结果不附加模板名。普通分叉匹配和相等比较随后只看到这些字段。若附加模板身份，同形值的相等或列表解构都会改变。

**Alpha 建议。** 模板确定构造次序和方法的接收者绑定。不同模板构造的值只要结构和各项身份相同就相等。字段缺失、重复或未知仍在构造时拒绝。字段查找和方法展开方式留给实现。

[§17 模板](Specification.md#s17) · [模板声明](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Declaration.vt) · [按声明顺序构造](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Update.vt)

<a name="d8"></a>

## D08 更新目标的结构要求

**现状。** §16.5 的完整覆盖只要求目标绑定存在。在局部更新中，保留部分也可以来自普通树投影。下例输入 X 时输出 `AX`。

```verto
Main [x] => See (x { & => 'A' })
See (Cell { s f }) => [s, f]
```

这里 x 是八位列表。新 Site 为 A，保留的 Form 是普通树 x 的投影。在另一个方向，若更新仅替换 Form，保留 Site 就会要求原目标具有可取得的 Site。

**推导。** 从同一对旧端点取值能解释交换为什么不会把两边都写成同一个值。[PatchOne 与 PatchForm](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Update.vt) 还决定了要保留哪些投影。Core 单独不能推出更新目标必须是 Cell，也不能推出静态名称是否合法。

| 更新 | 需要的旧信息 |
|---|---|
| 只改 `&` | 需要保留内容时按 D06 取得旧 Form，普通树也可以 |
| 只改 `#` | 需要保留位置时取得旧 Site，普通八位列表没有 Site |
| 两者全改 | 检查目标绑定，覆盖本身不读取任一旧字段 |

**Alpha 建议。** 同组右式只见旧绑定。右式显式引用旧值时仍按需观察。对八位列表只替换 Form 后，若只读新 Form 可以成功，若还要求旧 Site 就失败。实现可选择复制或原位更新，必须保存仍可观察的旧版本。

[§16 更新](Specification.md#s16) · [局部和完整覆盖](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Update.vt) · [词法检查回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/syntax.py)

<a name="d9"></a>

## D09 入口与特殊名称

**推导。** [独立文件](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Main.vt) 查找 `Main`，[工程](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Project/Publication.vt) 沿公开引用找到入口定义。改名保留身份，入口仍使用定义方的环境。规定哪些名字从这个环境取出，属于[入口选择](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Compilation/Program.vt)与[目标约定](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Target/ABI/Platform.vt)，Core 只接触已经选好的端点。

```verto
Main _ => ['A']
@Registers [x]
    Show => [x]
```

以上程序因默认选择机器状态入口而被拒绝。显式加入 `Platform ~ => ~` 后输出 A。仅声明一个同名普通身份不会使它成为规则。

**Alpha 建议。** 独立文件保留 `Main` 约定，工程使用指定入口。即使经过再导出，也在入口定义处查找以下绑定。

1. 先找可调用的 `Platform`。以空树求值后，`~` 选默认字节流，合法的单项或三项描述选状态接口，已定义的规则名选具名驱动。旧的 `[~, ~]` 拒绝，平台诊断为 E01。不能把非法结果当成缺省。
2. 没有该规则时才看 `@Registers` 的字段数，再没有则用默认字节流。
3. 状态映射按 `Access`、`Location`、目标默认解释的顺序选择。选定规则后，某次访问失配不能改用下一种映射。

这些拼写只在对应接口中有特定用途。查找表、寄存器分配和入口机器码可变。[#49 的回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/definitions.py) 覆盖不同名称共享同一实现地址的情形，不能据此把两个名称当作同一身份。

[§20 入口](Specification.md#s20) · [状态映射](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Machine/Access.vt) · [定义环境回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/project.py) · [名称身份回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/definitions.py)

<a name="d10"></a>

## D10 外部交互的共享与顺序

**推导。** [#47](https://github.com/anreonyr/Verto/pull/47) 的 [Wrap](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Process/Binding/Connect.vt) 把入口与九个服务名称交给选定的规则。[服务行](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Process/Binding/Calls.vt) 按普通规则参与匹配，实际传输由宿主完成。只看纯计算结果，两次引用与两次独立计算可能无法区分。换成写入，一次与两次的差异立即可见。因此要单独规定共享的单位。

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

**Alpha 建议。** 同一次被要求的服务应用只执行一次，后续引用共享结果。两个分别被要求的应用不能仅凭结构相等合并。没有被要求的子项不发起请求。可观察的先后由匹配需求与具体接口的确认点决定，不能由源码排版推断整棵树的执行顺序。单次输出先验证全部字节，再传输，短写只继续尚未交付的后缀。已完成的独立输出不会因后续失败撤回。

若程序要在等待输入前交付提示符，应先匹配写入的完成结果，再要求输入。默认字节流先读至输入结束，无法提供这一顺序。

服务列表及顺序属于当前 [Process 绑定](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/document/Targets.md#服务边界)。`S`、`R`、`X` 等请求字节属于 [Process.Run](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Process/Adapter.vt) 的协议。缓存槽、缓冲区大小、重定位、实际系统调用次数由实现决定，仍须遵守协议的完成与失败边界。RV64I 只承诺字节流。

[§14 观察](Specification.md#s14) · [§22 字节流与服务](Specification.md#s22) · [共享与嵌套输出](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/ports.py) · [短传输](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/service.py)

<a name="d11"></a>

## D11 诊断兼容性

**现状。** 以下工程同时含有非法共享名称和重复导出。

```verto
Build ~ => ["A", "Run", [
    ["A", "A", [["Body.vt"], "1abc", ~, "Run Run"], ~]
]]
```

两版均先请求 `A/Body.vt`。提供 `Run x => x` 后拒绝工程。主线的内部首错字符为 `b`。移除数字词法后，#50 在 `1` 处即拒绝。仅保留重复导出时首错为 `R`。普通与诊断请求都先检查共享名。普通编译器没有将该内部标记作为用户诊断提供。

**推导。** 无法取得结果和取得空树在 Core 中已经可区分。哪个文件先被请求由工程规则决定，先检查哪一个拼写取决于实际观察顺序。把失败解释成某一段文字、首错编号或源码坐标则需要另外的诊断协议。

**Alpha 建议。**

- 保留本例的文件请求、最终拒绝与无有效载荷。诊断请求在资料未齐时也要发出相同请求。不能为了收集错误而额外求值未观察的树或触发新服务。
- 当前平台诊断通道保留 `OK` 与已有 E 类别的含义，详见[平台诊断](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/document/Platform.md#失败与诊断)。`OK` 仅说明该次规划未报告平台错误。例如独立正文 `Main x => Missing x` 的平台查询返回 `OK`，普通编译仍拒绝。不能把平台查询当作完整语法和名称检查。
- 用单错和双错对照检查先后关系。没有外部差别的内部标记、堆地址、消息排版与多个静态错误的完整排序不进入语言兼容承诺。若改变检查顺序会改变外部请求或必要观察，则必须保留原顺序。普通源码定位仍由 [#32](https://github.com/anreonyr/Verto/issues/32) 跟进。

[§19 工程](Specification.md#s19) · [§23 实现自由度](Specification.md#s23) · [请求回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/project.py) · [插桩](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/native.py)

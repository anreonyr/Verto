# Verto 语言规范草案

> 本稿按待审的 [#50](https://github.com/anreonyr/Verto/pull/50) 编写。复验示例请使用下方列出的实现提交及其配套种子。当前主线仍接受数字原子，字符与字节流也沿用旧表示。

第 4 稿 · Alpha 提案 · 对照 [5411f9b](https://github.com/anreonyr/Verto/tree/5411f9b47eb92ba0a67c50a1c08ef0440cca75e3) · [实现 #50 · b272c79](https://github.com/anreonyr/Verto/tree/b272c79c1b5c3801110b58a07aaefdf133341c75) · [D01–D11 的推导和取舍](Decisions.md)

本稿提出 Alpha 程序可以依赖的行为，供 1.0 审议。§2–§19 描述源码与工程，§20–§22 描述具体入口和接口。D 编号关联选择依据、反例与保留给实现的自由。D05 所列残缺标记的投影仍待修正。文中的“必须”仅适用于提议范围，不预先承诺跨版本兼容。

| 范围 | 条文 |
| --- | --- |
| 语言基础 | [§1 规范范围](#s1) · [§2 递归结构](#s2) · [§3 结构相等](#s3) |
| 源码表示 | [§4 词法](#s4) · [§5 字面量](#s5) · [§6 布局](#s6) |
| 身份与绑定 | [§7 身份](#s7) · [§8 变量](#s8) |
| 规则与替换 | [§9 规则](#s9) · [§10 应用](#s10) · [§11 匹配](#s11) · [§12 局部规则与绑定](#s12) · [§13 失败与终止](#s13) |
| 观察与状态 | [§14 观察](#s14) · [§15 Cell 与投影](#s15) · [§16 更新](#s16) |
| 模板与工程 | [§17 模板](#s17) · [§18 源码单元](#s18) · [§19 工程](#s19) · [§20 入口](#s20) |
| 外部接口 | [§21 机器状态接口](#s21) · [§22 字节流与具名驱动](#s22) |
| 实现与验证 | [§23 实现自由度与验证](#s23) |

示例中的程序只写正文。作为独立源码使用时，请按 §18 保留外部名称行。示例的输入输出采用 §22 的字节流约定。入门示例见[用 Verto 写规则](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/document/Language.md)。

<a name="s1"></a>

## §1 规范范围

对同一合法程序、同一输入和相同的外部接口，符合规范的实现必须保持下列可观察行为。

- 声明的身份、绑定的可见性和引用关系。
- 模式要求的观察、候选选择和替换结果。
- 在相同上下文中能观察到的结构、内容及其版本。
- 成功、失败和持续计算之间的区别。
- 指定接口下的外部操作、完成顺序及已提交的状态。

[Core](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Core/Rewrite.vt) 描述按路径选择、从同一输入接合分叉、交叉使用两个旧端点以及迭代至无下一步。这些关系约束给定表示下的替换。源码采用什么表示、匹配失败后如何选择、哪些子树必须被观察，由以下各节分别规定。§10 的 Apply 是源语言应用的记号，与 Core 中处理端点的同名规则分属不同层次。

本稿用“必须”和“不得”给出约束，用“可以”表示允许的选择。讨论计算结果时假定资源充足。文中的 Nil、Atom、Pair 和 Apply 是说明语义所用的记号。源程序无需声明它们。

<a name="s2"></a>

## §2 递归结构

**2.1 树。** 树由空树 Nil、具有身份的原子 Atom 和具有两个有序子树的分叉 Pair 递归组成。观察分叉时，其子树中可以仍有待完成的计算。Cell 对普通分叉模式的可见性见 [D05 Cell 的结构可见性](Decisions.md#d5)。

**2.2 空树。** `~` 表示 Nil。空树可以绑定、匹配、传递和返回。`~`、`[~]` 和 `[[~]]` 两两不同。

**2.3 分叉。** `[a : b]` 表示 Pair(a, b)。首部 a 和尾部 b 均可为任意树。尾部可以是原子。

**2.4 列表。** 列表是以 Nil 结束的连续分叉。逗号沿尾部展开，冒号指定最后的尾部。

| 源码 | 抽象结构 |
| --- | --- |
| `[a]` | Pair(a, Nil) |
| `[a, b]` | Pair(a, Pair(b, Nil)) |
| `[a, b : t]` | Pair(a, Pair(b, t)) |
| `[[a, b], c]` | Pair(Pair(a, Pair(b, Nil)), Pair(c, Nil)) |

**2.5 分组。** `(x)` 保留 x 本身。`[x]` 增加一层列表结构。空的 `()` 和 `[]` 均不合法。

**2.6 显式尾部。** 在源码中，去掉纯分组括号后，显式尾部不得直接写成 `~` 或方括号结构。`[x : ~]` 写作 `[x]`，`[x : ([y])]` 写作 `[x, y]`，`[x : [y : z]]` 写作 `[x, y : z]`。此检查不展开绑定，也不执行应用。`[x : xs]` 和 `[x : Rest input]` 均合法，即使求值后尾部恰好为空树。

[结构解析](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Tree.vt) · [尾部和分组回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/syntax.py)

<a name="s3"></a>

## §3 结构相等

**3.1 相等关系。** 两个空树相等。两个原子相等当且仅当身份相同。不同规则名可以[共用一个代码位置](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Evaluation/Sharing.vt)，比较时仍须保留各自的声明身份。两个分叉相等当且仅当首部相等且尾部相等。不同种类的节点不相等。

**3.2 分叉边界。** `[[a, b], c]` 与 `[a, [b, c]]` 可以具有相同的叶序和不同的结构。完整相等保留空叶与分叉。

**3.3 观察次序。** 在每个待比较的位置，先观察左值当前节点，再观察右值当前节点。若种类或原子身份不同，比较立即结束。分叉先比较首部，首部相等后才比较尾部。已完成的证明可以复用。

```verto
Main _ =>
    t <- ['A', Fault ~]
    Check [t, t]

Check [x, x] => ['Y']
Check _ => ['N']
Fault [_] => ~
```

两个位置引用同一份 t。比较仍须检查尚未完成的尾部，因此失败。实现仅凭两个地址相同便跳过这次观察，会错误地返回 `Y`。

[相等与短路](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Runtime/Equality.vt) · [四棵树的独立对照](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/trees.py)

<a name="s4"></a>

## §4 词法

**4.1 字符。** 源码语法使用 ASCII。行尾支持 LF 和 CRLF。行首每个空格贡献一个缩进单位，每个制表符贡献四个单位。

**4.2 注释。** 引号外的 `;;` 开始注释，直到行末。空行与仅有注释的行不产生候选。引号外的 `//` 和 `|` 在正文中不合法。

**4.3 名称。** 名称区分大小写。`A+B`、`A/B`、`-Z` 各为一个名称。`A&B` 中的 `&` 独立分词。名称可以含数字，如 `x5`。引号外以数字或负号紧接数字开头的词均拒绝。单独的 `_` 是忽略模式。

**4.4 空白。** 空格与制表符可以分隔单元。独立标点已经确定边界时可省去空白。例如 `[x,y]<-xs` 与 `[x, y] <- xs` 等价。

**4.5 符号。** 下表按使用位置归类。

| 符号 | 用途 |
| --- | --- |
| `~`、`.`、`*` | 空树和两个位原子 |
| `( )`、`[ ]`、`{ }` | 分组、分叉、Cell 与模板构造或更新 |
| `,`、`:` | 连续项、显式尾部 |
| `_`、`::` | 忽略、整体绑定 |
| `=>`、`<=` | 替换、反向书写的候选 |
| `<-`、`->` | 局部模式绑定、接收者应用 |
| `!`、`?` | 身份声明、身份引用 |
| `&`、`#` | Site、Form 投影 |
| `@`、`$` | 模板声明、当前接收者 |
| `;;` | 行注释 |

[词法](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Token.vt) · [引号与标点](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Quotes.vt) · [名称回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/project.py)

<a name="s5"></a>

## §5 字面量

模式和替换体采用同一份展开。展开只产生 §2 的原子、空树和分叉。普通匹配遵循 [§3](#s3)，不得再按源记号种类区分相同的树，也不得隐式求数值、补位或增减列表层次。[D01–D03 推导](Decisions.md#literals)

**5.1 位。** `.` 和 `*` 是两个不同的原子。一个项由单个位组成时得到该原子，由多个位组成时得到按书写次序排列的位列表。位之间可以留空格。`(.)` 等于 `.`，`[.]` 是单元素列表，`(.*)` 等于 `[., *]`，`[.*]` 等于 `[[., *]]`。普通位列表没有固有数值或位权方向。

**5.2 字节与数字。** 一个字节是以空树结束、恰含八个位原子的列表。字节接口约定最低位在前。`(........)` 是全零字节，区别于空树 `~`、位原子 `.` 和单元素列表 `[.]`。不提供数字原子。`5`、`05`、`-1` 在模式或替换体中均须拒绝。文本 `"05"` 与 `"5"` 不等，解释和转换由显式规则决定。[D01](Decisions.md#d1)

**5.3 字符。** 单引号内恰好写一个 ASCII 字符或下表的一种转义。直接书写时排除单引号、反斜杠、CR 和 LF。将其 ASCII 序号按 §5.2 展开。`'A'` 等于 `(*.....*.)`，`'5'` 等于 `(*.*.**..)`，`'.'` 与位原子 `.` 不同。空引号、多字符、未知转义和未闭合引号均须拒绝。[D02](Decisions.md#d2)

| 转义 | `'\0'` | `'\t'` | `'\n'` | `'\r'` | `'\"'` | `'\''` | `'\\'` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 字节值 | 0 | 9 | 10 | 13 | 34 | 39 | 92 |

**5.4 字符串。** 双引号之间允许零个或多个 ASCII 字符，排除双引号、CR 和 LF。下一个双引号结束字符串，行内未闭合须拒绝。反斜杠按原字符处理，`"\n"` 包含反斜杠和 n。每个字符产生一个八位列表，依次取 ASCII 序号的第 0 位到第 7 位，最低位编号为 0。位值 0 和 1 分别写作 `.` 和 `*`。所有八位组依源码次序组成外层列表。`""` 等于 `~`。目标机器字节序不改变展开。[D03](Decisions.md#d3)

**5.5 身份与转换。** `"A"`、`['A']`、`[(*.....*.)]` 相等。`'A'` 与三者都不相等。工程文本、机器字和字节流分别由 [§19](#s19)、[§21](#s21)、[§22](#s22) 解释。普通匹配不根据使用位置反转位序。实现可以共享已有分叉，也可以在需要时才构造它们。

[字符与字符串](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Token.vt) · [字符对照](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/syntax.py) · [字节、短路和拒绝](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/octets.py)

<a name="s6"></a>

## §6 布局

**6.1 逻辑行。** 圆括号与方括号内部允许跨行。换行时，若最内层未闭合的分隔符是花括号，保留行界供更新项分隔。分隔符必须配对。

**6.2 缩进。** 加深缩进可以延续上层共享前缀或建立局部候选表。同级分支按源码顺序排列。回退缩进时返回已有的上层。共享前缀中同一次声明在展开后保持同一身份。

**6.3 反向候选。** 以下写法依次提供 `'x' => 'A'`、`'y' => 'A'` 和 `'z' => 'B'` 三个候选。`<=` 让多个模式共用一个替换体，不要求自动求逆。

```verto
Class
    'A' <=
        'x'
        'y'
    'z' => 'B'
```

**6.4 续行。** 以 `->` 开始的续行接在前一逻辑行之后，形成按书写顺序组合的应用链。

[分隔符和续行](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Delimiter.vt) · [缩进与候选展开](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Scope.vt)

<a name="s7"></a>

## §7 身份

**7.1 声明。** `!Apple` 在所属词法作用域中声明一个身份。规则头也提供可引用的身份。

**7.2 引用。** `?Apple` 在可见的词法环境中引用已有身份。未解析的引用使源码不合法。

**7.3 前向引用。** 同一作用域中的声明可以先引用后书写。例如下列程序输出 `A`。

```verto
Main _ => Read ?Apple
Read !Apple => ['A']
```

**7.4 唯一性。** 同一规则头的多个候选共用规则身份。同一作用域内两个独立的同名 `!` 声明冲突。不同子作用域的同名声明可以具有不同身份。下例输出 `N`。

```verto
Main _ => Compare [[!Apple], [!Apple]]
Compare [x, x] => ['Y']
Compare _ => ['N']
```

**7.5 作用域。** 内层声明优先于外层名称。顶层规则和顶层 `!` 声明可以遮蔽外部词汇或共享名。工程导入别名的冲突规则见 §19.4。

[声明位置](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Scope.vt) · [身份与作用域回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/syntax.py)

<a name="s8"></a>

## §8 变量

**8.1 首次绑定。** 模式中普通变量第一次出现时，绑定对应的完整树。绑定本身不要求展开该树。

**8.2 重复绑定。** 同一模式中再次出现的普通变量要求按 §3 比较对应的结构。`Same [x, x] => 'Y'` 只在两项相等时选中。

**8.3 忽略。** `_` 匹配任意结构，不建立可引用的绑定，也不要求取得对应内容。多个 `_` 相互独立。

**8.4 整体绑定。** `whole :: [x : xs]` 保留整体 whole，同时以内部模式匹配首部 x 和尾部 xs。即使替换体不使用 whole，内部模式的检查仍须成立。

**8.5 变量与身份。** 在 `Main [Apple] => Match [Apple, ?Apple]` 中，普通变量 Apple 取自输入，`?Apple` 取自词法声明。替换体中的普通名称先查局部变量，再查可见身份。

[名称解析](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Rule/Binding.vt) · [模式捕获](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Rule/Pattern.vt)

<a name="s9"></a>

## §9 规则

**9.1 形式。** 一条规则包含规则头、输入模式和替换体。

```verto
Reverse xs => Turn [xs, ~]

Turn
    [~, tail] => tail
    [[x : xs], tail] => Turn [xs, [x : tail]]
```

**9.2 单树输入。** 一次应用接收一棵树。`Turn [xs, ~]` 的输入是一个有两项的列表。

**9.3 候选。** 相同规则身份可以具有多个候选。按照源码顺序选择第一个匹配的候选。

**9.4 替换体。** 使用当前候选获得的绑定解释替换体。替换体可以引用已有绑定，构造空树、原子或分叉，并在需要的地方应用其他规则。构造分叉无需先完成其中所有应用。

[替换体构造](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Rule/Replacement.vt) · [反转程序](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/Reverse.vt)

<a name="s10"></a>

## §10 应用

**10.1 结合方向。** `F G x` 等价于 `F (G x)`。`F x`、`F (x)` 和 `F(x)` 表示同一次应用。`F(x, y)` 不合法。两项输入可写成 `F [x, y]`。

**10.2 构造。** `[F : x]` 直接构造分叉。即使 F 具有规则定义，单纯构造这个分叉也不会应用 F。

**10.3 动态应用。** 用 Apply(f, x) 表示对输入 x 应用头 f。当应用结果被要求时，按头部的结构处理。

| 头部 f | Apply(f, x) 的含义 |
| --- | --- |
| Nil | Pair(Nil, x) |
| 没有规则定义的已知原子 a | Pair(a, x) |
| 具有规则定义的原子 | 按 §11 尝试该规则的候选 |
| Pair(g, s) | Apply(g, `[s, x]`)，可递归重复 |

最后一行把保存的输入 s 和本次输入 x 组成两项列表。以下程序输出 `AB`。

```verto
Main _ => Through ['B', [Both : 'A']]
Through [x, f] => f x
Both [a, b] => [a, b]
```

**10.4 名称与耗尽。** 无法解析的源码名称在静态检查时被拒绝。已知原子可以按上表构造分叉。具有定义的头耗尽候选时求值失败，不能改走构造路径。

[应用展开](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Rule/Candidate.vt) · [编译时选择](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Compilation/Construction.vt) · [x64 动态调用](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Target/ABI/X64/Dispatch.vt)

<a name="s11"></a>

## §11 匹配

**11.1 匹配条件。** 每次尝试从当前可见的外层绑定开始。一个候选内部的所有条件必须同时成立。

| 模式 | 条件 |
| --- | --- |
| `_`、首次出现的普通变量 | 任意结构，变量另建立绑定 |
| 重复的普通变量 | 与已有绑定结构相等 |
| `~` | 空树 |
| 字面量、`?Name` | 匹配对应结构或指定身份 |
| `[p : q]` | 输入是分叉，首部匹配 p，尾部匹配 q |
| `x :: p` | 绑定整体，并满足 p |
| `&p` | 输入具有 Site，以 Site 匹配 p |
| `#p` | 以 Form 投影匹配 p，按 p 的需要观察 |
| `Cell { p q }` | 输入是 Cell，Site 和 Form 分别匹配 p 和 q |

**11.2 次序。** 先检查当前节点所需的结构，再依次检查首部、尾部。确定不匹配后停止该候选的剩余检查，丢弃该候选的局部绑定。观察过程中发生的求值失败按 §13 处理。

**11.3 不可跳过的观察。** 下例输入 `L` 时必须先观察 `Fault ~`，从而失败。输入 `R` 时首项已经不配，下一候选直接返回 `N`。即使实现知道第一条 Test 候选最终一定不配，仍须保留前一种失败。

```verto
Main ['L'] => Test [Fault ~, 'B']
Main ['R'] => Test ['B', Fault ~]
Test ['X', 'A'] => ['Y']
Test _ => ['N']
Fault [_] => 'X'
```

[匹配顺序](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Rule/Pattern.vt) · [候选检查](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Compilation/Guard.vt) · [投影次序回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/syntax.py)

<a name="s12"></a>

## §12 局部规则与绑定

**12.1 局部候选。** 替换体可以对一个表达式的结果继续匹配。显式局部候选遵循普通候选的优先级和耗尽规则。

```verto
Main xs => xs
    ~ => ['E']
    [x] => [x]
    _ => ['M']
```

**12.2 局部作用域。** 局部候选可引用外层绑定。局部模式不得遮蔽外层已绑定的变量。一个分支的变量对兄弟分支不可见。

**12.3 局部绑定。** `pat <- expr` 用 pat 匹配右式。成功后在扩展的环境中解释余下表达式。形状不匹配时，隐式后备候选成功返回空树。匹配所需的计算或已选中的替换体发生失败时，失败向外传播，不重试外层候选。见 [D04 局部绑定不匹配](Decisions.md#d4)。

**12.4 延迟。** 绑定变量无需立即完成右式，下例输出 `A`。

```verto
Main _ =>
    x <- Fail ~
    ['A']
Fail [_] => ~
```

[局部表](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Rule/Local.vt) · [绑定展开](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Scope.vt) · [局部候选回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/syntax.py)

<a name="s13"></a>

## §13 失败与终止

**13.1 不匹配。** 只有匹配条件不成立时，才可继续尝试下一候选。

**13.2 耗尽。** 具有定义的应用或显式局部表耗尽所有候选时，求值失败。

**13.3 选择完成。** 一旦选中替换体，内部失败向外传播，不能重试外层候选。下例输入 `A` 时已选中第一条 Choose，`Fault 'A'` 失败，不能回退得到 `N`。

```verto
Main xs => Choose xs
Choose [x] => Fault x
Choose _ => ['N']
Fault ~ => ['Y']
```

**13.4 空结果。** `Empty _ => ~` 成功产生空树。调用者可以继续匹配这个结果。失败没有交付这样的值。

**13.5 持续计算。** `Forever x => Forever x` 被要求时可以持续替换。相邻两步结构相同不足以判定计算结束。未被要求的此类计算不得阻止必要结果产生。

**13.6 结果的区分。** 不匹配允许选择其他候选。成功交付一棵树，其中包括空树。失败中止当前必要计算。持续计算尚未交付结果，不能被实现擅自改判为不匹配。实现的资源上限另行说明。

[候选选择与失败传播](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Rule/Candidate.vt) · [局部绑定和失败对照](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/syntax.py) · [Core 有限前缀对照](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/core.py)

<a name="s14"></a>

## §14 观察

**14.1 按需观察。** 计算只需满足当前上下文要求的结构与内容。下例输出 `A`。

```verto
Main _ => First ['A', Forever ~]
First [x, _] => [x]
Forever x => Forever x
```

**14.2 局部性。** 观察分叉是否存在，无需同时取得两个子结构的内容。观察某个子结构，也不自动要求观察其兄弟。匹配、比较、投影和外部接口分别决定所需范围。

**14.3 共享。** 同一绑定的多次使用必须具有一致的逻辑结果。对于纯计算，允许缓存、复用、复制、特化或消除中间结果，前提是保留所需的观察、身份、失败和终止性质。同一次服务应用的结果由引用者共享。不得将两个独立且被要求的写入仅凭参数相同合并。详见 §22.7 与 [D10 外部交互的共享与顺序](Decisions.md#d10)。

**14.4 阶段。** 对相同的已知输入，在相同的普通规则环境和观察要求下，编译期解释、特化与运行期执行须保持相同的匹配、替换及失败行为。

[观察](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Evaluation/Observation.vt) · [延迟与共享](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Runtime/Delay.vt) · [共享回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/Sharing.vt)

<a name="s15"></a>

## §15 Cell 与投影

**15.1 构造。** `Cell { s f }` 关联位置 Site 和内容 Form。两个字段各可为任意树，包括空树或另一个 Cell。字段间不写逗号。首字段为应用时写作 `Cell { (Register 'P') value }`。普通构造不触发物理写入。

**15.2 Site。** 对 `c <- Cell { s f }`，`&c` 取得 s，无需观察 f 的内容。

**15.3 Form。** 对同一 c，`#c` 取得 f，保留其完整分叉，无需观察 s 的内容。

**15.4 投影模式。** `[&s, &s]` 要求两个 Site 结构相等。`[#f, #f]` 比较两次 Form 投影的结果。`c :: Cell { s f }` 同时保留整体和两个字段。投影仅被变量接收且变量未被使用时，无需强制取得该投影的内容。

**15.5 Site 不成立。** 对普通字节列表，以下程序的 Site 模式不匹配，下一候选输出 `N`。若改为 `Main xs => [&xs]`，输出要求表达式取得 Site，求值失败。

```verto
Main xs => See xs
See &s => [s]
See _ => ['N']
```

**15.6 普通树的 Form。** 对由普通原子和空树构成的树，按先首后尾的顺序收集原子，跳过空树。零个原子返回 `~`，一个原子返回该原子本身，多个原子返回叶序列表。`#[[*, .], [~, *]]` 得到 `[*, ., *]`。普通树 `"AB"` 投影后为含十六个位原子的平坦列表，字节间的分组消失。一旦要求这种投影，即使后续只取首项，也必须完成原树的全部叶序观察。若投影根本未被要求，仍按 §15.4 处理。对照见 [D06 普通树 Form 的观察范围](Decisions.md#d6)。

**15.7 完整相等。** 两个 Cell 完整相等要求 Site 和 Form 分别结构相等。仅 Site 相等或仅 Form 相等都不充分。

**15.8 结构可见性。** 普通分叉模式可把完整 Cell 分解为 `[tag, site : form]`，并用取出的标记按相同形状重建。标记身份可传递，内部编号未规定。普通外层树的叶序包含内嵌 Cell 的标记和两个字段的叶序。缺少字段的标记树不匹配完整 Cell，残缺标记的投影问题见 [D05 Cell 的结构可见性](Decisions.md#d5)。

[字段与标记](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Cell.vt) · [投影实现](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Evaluation/Projection.vt) · [投影对照](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/Cells.vt) · [未使用的投影](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/syntax.py)

<a name="s16"></a>

## §16 更新

**16.1 结果。** 更新产生一份新结构，旧绑定保持有效。下例输出 `SASB`。

```verto
Main _ =>
    a <- Cell { 'S' 'A' }
    b <- a { # => 'B' }
    [&a, #a, &b, #b]
```

**16.2 局部更新。** 对 Cell，`c { & => s }` 只替换 Site，`c { # => f }` 只替换 Form。

只替换 Site 时按需取得原目标的 Form，普通树也适用。只替换 Form 时，若要求保留的 Site，就必须从原目标取得它。对普通八位列表作此更新后只读取新 Form 可以成功，要求旧 Site 则失败。

**16.3 联合更新。** 同组所有右式都使用更新前的绑定。`$ { a => b, b => a }` 交换两个字段。调整子句顺序不能使其中一个右式读到另一个子句产生的新值。右式仍按需观察。

| 写法 | 结果 |
| --- | --- |
| `$ { #a => #b, #b => #a }` | 交换内容，位置保留 |
| `$ { &a => &b, &b => &a }` | 交换位置，内容保留 |
| `$ { a => b, b => a }` | 交换整个字段 |

**16.4 未更新部分。** 未指定的部分保留原有结构与绑定含义。

**16.5 完全覆盖。** 更新目标必须合法绑定。两个字段均被覆盖时，覆盖操作不得强制读取被舍弃的值。右式若另行引用旧值，按该引用的需要观察。下例即使输入为空也输出 `ab`。对原结构的要求见 [D08 更新目标的结构要求](Decisions.md#d8)。

```verto
Main xs =>
    old <- Fault xs
    fresh <- old { & => 'a', # => 'b' }
    [&fresh, #fresh]
Fault [x] => x
```

**16.6 冲突。** 拒绝重复指定同一目标、同时指定整体与其局部、更新不存在的字段、引用未绑定的目标以及空更新。这里检查源码中的目标关系。不同逻辑位置映射到重叠机器字节时另按 §21.5 处理。

**16.7 整体别名。** `Turn whole :: [a, b] => whole { a => b, b => a }` 可以沿整体模式提供的内部位置重建结果。

[更新展开](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Update.vt) · [替换与保留](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Rule/Replacement.vt) · [交换回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/syntax.py) · [完全覆盖及拒绝用例](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/syntax.py)

<a name="s17"></a>

## §17 模板

**17.1 声明。** `@State [a, b]` 声明有序字段。字段名不得重复。

**17.2 构造。** 构造时必须恰好提供全部字段，每个字段只提供一次。字段次序由声明确定。构造结果是普通字段列表，不含额外的模板身份。同形且对应字段结构相等的两个值，即使来自不同模板也相等。见 [D07 模板的结构身份](Decisions.md#d7)。

**17.3 方法。** 一个方法具有一个接收者，可额外接收一棵显式输入树。同一作用域下一个方法名只能属于一个模板，同名候选必须一致地要求或省略显式输入。

**17.4 接收者。** `$` 引用当前方法的完整接收者。方法体中可以直接引用相应字段。方法外不得引用 `$`。

**17.5 连续应用。** 每个 `->` 把前一结果作为下一方法的接收者。下例输入 `AB`，构造的字段按声明顺序为 A、B，交换后为 B、A，再更新为 B、D，最终输出 `BD`。

```verto
Main [x, y] =>
    State { b => y, a => x }
        -> Turn
        -> Change 'D'
        -> Show

@State [a, b]
    Turn => $ { a => b, b => a }
    Change x => $ { b => x }
    Show => [a, b]
```

[模板签名与接收者](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Declaration.vt) · [方法链回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/Methods.vt)

<a name="s18"></a>

## §18 源码单元

**18.1 独立源码。** 第一行列出以空白分隔的外部名称。没有外部名称时仍须保留这一空行。默认入口为 `Main`。

**18.2 工程源码。** 片段从正文开始，工程描述提供共享名称、依赖和导出。

**18.3 有序组合。** 普通源码按声明顺序组合，在相邻片段之间插入换行，保留候选顺序并隔开行注释。生成器的输入片段按原始字节直接拼接，保留 NUL 和文件尾部。

[独立文件与首行](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Syntax/Source.vt) · [工程片段](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Project/Fragment.vt) · [生成器回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/project.py)

<a name="s19"></a>

## §19 工程

**19.1 描述。** 工程描述由普通规则产生。依次读取有序源码、共享名称、直接导入和导出名称。路径和名称等文本采用 §5.4 的八位组列表。等价的显式位结构同样有效。`"A"` 与 `['A']` 可互换，单个字节 `'A'` 缺少外层列表。下例从 Sequence 导入 Reverse，在本地取名 Flip。

```verto
Main ~ => [
    ["Main.vt"], ~,
    [[[~, "/Sequence", ["Project.vt", "Main"]], "Reverse", "Flip"]],
    "Run"
]
```

**19.2 实例。** 同一文件可以装入多个实例。不同实例拥有各自的私有声明身份。两条依赖接到同一实例时共享相应身份，物理文件路径不足以决定身份。

**19.3 共享名称。** 共享名称按共同拼写取得身份，可由顶层规则或 `!` 声明遮蔽。独立文件的外部名称行允许同词重复，仍指向同一身份。工程共享表要求名称唯一。

**19.4 导入。** 直接导入可以沿用原名或指定本地别名。别名保留原身份、声明种类和定义环境。导入别名不得与其他导入别名、共享名称或本地顶层声明冲突。

**19.5 导出。** 导出公开已有绑定。名称必须存在，每个名称只能导出一次。

**19.6 再导出。** 导入的名称允许再次导出。沿途的改名和再导出都保留原绑定，不能让普通共享原子凭空获得规则定义。

**19.7 依赖替换。** 上层可以显式指定直接依赖的实例。已被替换的默认描述不求值。实际指向同一实例的来源必须一致。基线要求显式实例绑定及端口替换均能用到。

**19.8 循环引用。** 允许工程相互依赖。沿公开引用能够到达真实定义时可取得该绑定。若重复进入同一实例的同一未完成导出且始终没有定义，则解析失败。

**19.9 静态检查。** 已装入的源码中，未调用规则的未解析引用、非法局部遮蔽、无主更新仍须被拒绝。可达实例中未被使用的导入也须完成解析。该要求不强制求值 §19.7 中已经被替换的描述。

[工程描述与实例](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/document/Project.md) · [绑定](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Rule/Binding.vt) · [别名环](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/project.py) · [同一源码的不同实例](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/project.py)

<a name="s20"></a>

## §20 入口

**20.1 选择。** 工程构建目标给出根实例、入口名称和显式绑定。入口必须解析到公开且有规则定义的身份。仅有共享原子或 `!` 声明不能充当入口。工程描述文件名及其入口规则名由选择器给出。

**20.2 定义环境。** A 将 B 的 Run 改名为 Start 后再导出。若构建目标选择 A 的 Start，入口使用 B 中 Run 的定义环境。A 中的同名平台规则不会替换 B 的绑定。

**20.3 选择顺序。** 在入口的定义环境中，先查找可调用的 `Platform` 规则。存在时以空树求值，按下表选择接口。非法结果不能退回缺省选择。缺少该规则时，若有 `@Registers` 则按其字段数分配默认入站位置，否则采用默认字节流。仅声明一个同名身份不构成规则。

| `Platform ~` 的结果 | 解释 |
|---|---|
| `~` | §22 默认字节流 |
| 已定义的规则名 | §22.6 具名驱动 |
| `[sites]` 或 `[sites, scratch, protected]` | §21 状态接口，仍需检查映射和寄存器约束。`[~]` 没有入站 Cell |
| 旧写法 `[~, ~]` | 拒绝，平台诊断 E01 |

这些名称的特殊用途限于对应接口，参见[平台选择](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Target/ABI/Platform.vt)与 [D09 入口与特殊名称](Decisions.md#d9)。

[入口查找](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Project/Publication.vt) · [再导出的入口](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/project.py) · [独立后端绑定](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/project.py)

<a name="s21"></a>

## §21 机器状态接口

本节适用于当前提案的单线程通用寄存器与普通内存。并发、设备寄存器及外部服务的提交保证需由对应接口另行规定。

**21.1 位置。** 平台把逻辑 Site 映射到物理位置。两个结构不同的 Site 可以重叠。普通模式仍按原始树比较 Site。

**21.2 访问映射。** 优先使用 `Access` 规则，读取传入 `['r', site]`，写入传入 `['w', site]`。没有该规则时使用 `Location site`。两者都没有时按目标默认解释。选中的映射未命中时不回退。只在需要时解释位置。

**21.3 版本。** 对入站 Cell x，`#x` 指入站内容，包含确定其地址所需的依赖。平台内容表达式 `['?', site]` 在当前阶段开始时重新读取。保存指针不会冻结指向的内容。

设入站指针指向 A，A 为 17，B 为 34。第一批把 A 写成 55，并把指针改为指向 B。下一阶段的三个观察如下。

| 观察 | 结果 |
| --- | --- |
| 保存的入站内容 | 17 |
| 通过保存的入站指针重新读取 | 55 |
| 通过当前位置重新读取 | 34 |

**21.4 阶段。** 同批右式观察该批开始时的状态。`[';', batch, next]` 先提交 batch，再处理 next。

**21.5 重叠写入。** 同批目标要求写入同一个物理字节时，各项对这个字节的要求必须一致。静态可判的冲突在编译期拒绝。不能用目标排列次序裁决。

**21.6 提交。** 动态冲突必须在本批目标写入前报告，之前已完成的批次可以保留。寄存器、位宽、字节序、状态包及退出码见[机器状态与调用约定](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/document/Platform.md)。

**21.7 写入。** 单个位或含 1 至 64 个位原子的平坦列表按高位在前解释，左侧补零至 64 位。`*` 和 `[*]` 均写入 1，但普通匹配仍能区分。`'A'` 对应 `(*.....*.)`，按此规则写入 130。`"A"` 多一层列表，不能直接写入。空树、超过 64 位的列表及非法常量须拒绝。平台另有取值和加法表达式。寄存器号与访问宽度使用 §5.2 的字节约定，静态位移按机器内容解释。

**21.8 入站内容。** 入站内容按高位在前呈现为 64 位列表，窄读取先零扩展。整字比较须匹配完整结构。短模式 `(*.*)` 即使写入值为 5，也不匹配值为 5 的入站字。`[*, ., a, b : tail]` 先约束最高两位，再绑定两个位和余下 60 位。重复绑定按 §3 比较。重新排列捕获的位可以组成新字段。

**21.9 按需观察。** 仅要求分叉形状时不要求读取位置。前位失配不观察未要求的尾部或后续位置。使用捕获的位时遵循 §21.3 的原内容和地址依赖。实现可以合并同一版本的读取和连续位测试，须保留必要访问、失配与失败的次序。

[入站内容](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Evaluation/Specialization.vt) · [字段组装](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Machine/Content.vt) · [整字、逐位、改址和失配](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/machine/bitstrings.py) · [位序示例](Decisions.md#d3)

[观察依赖](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Machine/Snapshot.vt) · [版本回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/machine/snapshots.py) · [重叠回归](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/machine/states.py)

<a name="s22"></a>

## §22 字节流与具名驱动

§22.1–§22.5 约束默认字节流。具名驱动按 §22.6–§22.7 选择何时调用服务。

**22.1 输入。** 默认入口读至标准输入结束，将字节按原顺序组成以空树结束的列表，再交给入口。每个输入字节按 §5.2 呈现为八位列表，覆盖 0 至 255。

**22.2 输出。** 返回值须为以空树结束的字节列表。`~` 成功输出零字节，`"A"` 与 `['A']` 都输出 A。`'A'`、`[~]`、`['A' : 'B']`、`[(.......)]`、`[(.........)]` 均不合法。静态字面量、输入与运行时重新构造的同形树按同一规则验证。

**22.3 验证。** 在本次输出开始写入之前验证它的整个结果。按外层顺序检查每项，先检查分叉和当前位，再检查尾部，八位后要求空树。若 `Main _ => ['A', Fault ~]` 中的 `Fault ~` 求值失败，不能输出前缀 A。

**22.4 部分完成。** 一次成功写入可以只完成请求的正长度前缀。后续写入从尚未完成的位置继续，不重复发送。非空写请求报告零进展时判为失败。系统写入失败时，已经交付的字节可以保留。

**22.5 退出。** 此协议成功退出码为 0，失败退出码为 1。不得由这些约定推论所有入口都必须以标准输入输出为界。

**22.6 具名驱动。** 当前 [Process 绑定](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Process/Binding/Connect.vt) 给选定规则传入 `[main, input, output, args, self, read, publish, run, log, fail]`。第一项是入口身份，随后是九个可调用的服务名称。驱动可以只匹配其中一部分。驱动返回后不自动拆解结果树，不把它当作字节列表或请求对。具体服务的可用性和参数见[服务边界](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/document/Targets.md#服务边界)。RV64I 只提供字节流。适配规则使用的请求字符不属于 Core。

**22.7 效果与提交。** 仅传递服务名称或构造含有未被要求的调用的子树不会发起操作。对同一次已完成调用的再次观察复用其结果。不同的调用分别按照匹配与求值需要执行。每次 `output` 独立遵循 §22.3–§22.4。校验其参数时可以先完成另一调用，后续失败不撤销已交付的独立输出。具体对照见 [D10](Decisions.md#d10)。

[接收、验证与发送](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Process/Binding/Stream.vt) · [服务调用](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Process/Binding/Calls.vt) · [部分读写和失败](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/service.py) · [尾部失败](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/LateFailure.vt)

<a name="s23"></a>

## §23 实现自由度与验证

**23.1 优化。** 实现可改变下表右列，只要满足左列的可观察要求。

| 保留的行为 | 实现可选的方法 |
| --- | --- |
| 结构、身份和引用关系 | 节点布局、名称编码、查找表、环境捕获 |
| 匹配优先级、必要观察和失败传播 | 决策树、检查合并、特化、内联 |
| 共享结果和终止性质 | 延迟槽、缓存、相等证明、内存回收 |
| 旧版本、冲突及已提交状态 | 路径复制、原位更新、快照、寄存器分配 |
| 入口的定义环境与外部约定 | 工程装配、调用栈、系统适配、指令选择 |

[Core 的替换规则](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Core/Rewrite.vt)在[编译请求中接合端点](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/Compiler/Main.vt)。[独立模型测试](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/runtime/core.py)检查这些规则的行为。用户规则按 §9–§14 解释，无需把整棵结果反复归约到不能变化为止。Core 内部表示“没有下一步”的空树也不改变 §13.4 的成功空结果。

**23.2 自举。** 自举不动点、种子复现和互编一致性是[发行验证](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/document/Targets.md)的不同检查。允许新版后端[收敛到不同的镜像](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/fixedpoint.py)。语言兼容性不要求跨版本或跨实现生成相同的机器码。

**23.3 诊断。** 普通编译拒绝时不得发布成功镜像。工程请求的外部顺序和必要观察必须保持。诊断查询遵守相同的缺失文件请求顺序。[平台诊断](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/document/Platform.md#失败与诊断) 的 `OK` 仅说明未报告平台规划错误，不能代替普通编译。已定义的错误类别按该接口解释，措辞、内部首错标记和未另行约定的静态错误排序由实现决定。见 [D11](Decisions.md#d11)。

**23.4 验证入口。** 在本稿所链接实现版本的源码树中使用配套种子，从仓库根目录运行以下命令。Linux 使用 `python3`，Windows 使用 `python`。

```sh
python3 -Bu test/verify.py language
python3 -Bu test/verify.py octets
python3 -Bu test/verify.py projects
python3 -Bu test/verify.py service
python3 -Bu test/verify.py
```

前四条分别检查语言、字节、工程和系统服务。最后一条含堆、布局、机器状态、自举和互编。具名驱动的共享和提交顺序另由 [ports.py](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/test/ports.py) 在只检出本机种子的独立环境中验证，运行条件见 [CI](https://github.com/anreonyr/Verto/blob/b272c79c1b5c3801110b58a07aaefdf133341c75/.github/workflows/verify.yml)。

# 从空括号迁移到 `~`

从 `c867df5` 迁移时，先把语法里的空串写成 `~`，再逐条检查调用和模式是否需要外层单项串。双引号和行注释中的字符原样保留。含有 `~` 的旧名称需要改名。

| 旧源码 | 新源码 | 结构 |
|---|---|---|
| `()` | `~` | 空串 |
| `(())` | `(~)` | 含一个空串 |
| `((),())` | `(~,~)` | 含两个空串 |
| `((()) xs)` | `(~ : xs)` | 在 xs 前加一个空元素 |
| `"()"` | `"()"` | 两个 ASCII 字节 |

Core 和 Layout 都拒绝空括号。字符串 `"~"` 仍含一个字节。`_` 可以匹配任意一项，`~` 只匹配空串。

## 如何判断一层能否去掉

检查同一规则的所有子句、递归调用、其他调用者和生成这段源码的程序。若每次都把输入放进单项串，所有子句都先拆这一层，就让规则直接接收输入。调用者也必须同步改写。没有给读取器添加自动展开单项串的规则。

[MaxAlign](../source/Language/Layout/source/Space/Bounds.vt) 的旧空分支写成 `(()) => (())`。仅换符号得到 `(~) => (~)`。输入端去掉调用封装后得到下列定义。

~~~verto
MaxAlign
    ~ => (~)
    ((x) xs) => MaxWidth (Required(x),MaxAlign xs)
~~~

空字段表的默认对齐量是一。把右侧也换为 `~` 会使其变成零。[CountItems](../source/Language/Layout/source/Matching/Substitute.vt) 每消费一个元素就在结果前增加一项，即使该元素本身为空也要计数。

~~~verto
CountItems
    ~ => ~
    ((_) xs) => (~ : CountItems xs)
~~~

## 三个导出规则改变了输入形状

| 导出 | 原调用 | 新调用 |
|---|---|---|
| [Bytes](../source/Library/Octets/source/Convert.vt) | `Bytes (())` | `Bytes ~` |
| [FlattenBits](../source/Library/Octets/source/Convert.vt) | `FlattenBits (fields)` | `FlattenBits fields` |
| [Shape](../source/Library/Structure/source/Tree.vt) | `Shape (tree)` | `Shape tree` |

两种旧调用只换空串符号仍能运行，但结果会改变。

- `Shape (~)` 返回 `(~)`。要取得空树的形状，请传 `Shape ~`。
- `FlattenBits (((.),(*)))` 返回两个分组 `((.),(*))`。去掉多余的一层，`FlattenBits ((.),(*))` 才得到 `(.,*)`。

保留原有输入形状的规则仍按各自定义调用，例如 `Form(tree)` 和 `Length(tree)`。

生成过 Verto 源码的工程需重新生成相关片段。[Export](../source/Language/Layout/source/Export/source/Main.vt) 生成的调用改为 `Box f32 Unbox arg`，与 [Quote](../source/Language/Layout/source/Emission/Quote.vt) 的单参规则配套。[Lift](../source/RV64I/Choice/source/Lift/source/Main.vt) 生成 `Catalog ~`。

## 从旧种子重建

在完整克隆的根目录运行以下命令。日常构建和 `make verify` 无需旧提交。

~~~sh
make build/run build/supply
python3 -B test/upgrade.py
~~~

[复核脚本](../test/upgrade.py)固定了输入与目标。旧编译器把 `~` 读成名称。`core ~` 会捕获输入，右侧的 `~` 也跟着引用这份输入。在 [Build.vt](https://github.com/anreonyr/Verto/blob/0f166925e0337ce9645aeb8f33341426d67131b8/source/Build.vt#L16) 的 `Choice (selector)` 中，左侧只绑定 selector，右侧的 `~` 没有来源。旧种子在首次请求依赖前就拒绝整个文件。仅把这一处改回 `()`，它就会请求 `Language/Compiler/Project.vt`。此对照只验证首次请求。

1. 从 `c867df5` 取种子和源码。在临时副本的 `Lex.vt` 中将 126 从名称字符移出，加入 `Kind (126) => Mark (G(()))`。这条规则用旧语法写出空分组。
2. 让旧种子编译这个副本。得到的过渡编译器既理解空括号，也能读取 `~`。
3. 用它编译 `0f16692` 原样的源码。新版本的 Core 和 Layout 已拒绝空括号。最后才从该提交取出目标种子作逐字节对照。

| 阶段 | 工程输入字节 | ELF 字节 | ELF SHA-256 |
|---|---:|---:|---|
| 起点 `c867df5` | — | 1,247,336 | `fa7229bfbbdbe718c3089f37f652ee5ac2e68a1e4ba3b1ef0f03ddcb1aeaf1df` |
| 过渡读取器 | 88,492 | 1,247,536 | `6b30009c5f88b1bd27af14e99d4cfac31fd390a1fb68c3a0c0539eaae7eea2c6` |
| 空串版 `0f16692` | 87,797 | 1,232,928 | `8be1e02860c858f1f972effd429bc707b0115683b36132fec37b2e3f0d908c19` |

两次完整工程输入的摘要也由脚本核对。起点之前的[历史读取器缺口](modules.md#从改造前的编译器复核种子)仍由 [#31](https://github.com/anreonyr/Verto/issues/31) 跟踪。

## 核对范围

基线的 100 份非测试 `.vt` 源码中有 373 处 `(())`。其中 191 处固定空输入、81 处一般单参规则、12 处拒绝路径、23 处导出接口及其调用，共消去 307 处封装。其余 66 处中，29 处改为冒号前插，33 处表示一格或数值一，3 处区分分支，1 处构造空名称。词法规则另增的 `G(~)` 要把空内容交给后续的两项模式。

用 `make verify` 检查自举、复现和测试。空串的针对性检查见 [test_empty.py](../test/test_empty.py)。历史实验依照各自记录的基线读取。

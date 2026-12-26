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

特别留意 `Shape (~)`。它现在返回 `(~)`，要取得空树的形状请传 `Shape ~`。保留原有输入形状的规则仍按各自定义调用，例如 `Form(tree)` 和 `Length(tree)`。

生成过 Verto 源码的工程需重新生成相关片段。[Export](../source/Language/Layout/source/Export/source/Main.vt) 生成的调用改为 `Box f32 Unbox arg`，与 [Quote](../source/Language/Layout/source/Emission/Quote.vt) 的单参规则配套。[Lift](../source/RV64I/Choice/source/Lift/source/Main.vt) 生成 `Catalog ~`。

## 核对范围

基线的 100 份非测试 `.vt` 源码中有 373 处 `(())`。其中 191 处固定空输入、81 处一般单参规则、12 处拒绝路径、23 处导出接口及其调用，共消去 307 处封装。其余 66 处中，29 处改为冒号前插，33 处表示一格或数值一，3 处区分分支，1 处构造空名称。词法规则另增的 `G(~)` 要把空内容交给后续的两项模式。

用 `make verify` 检查自举、复现和测试。空串的针对性检查见 [test_empty.py](../test/test_empty.py)。历史实验依照各自记录的基线读取。

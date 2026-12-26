# Verto 的 Site、Cell 与 Form

一次匹配可以同时留下原实参和从它取出的串。在 `a :: #v` 中，a 保留原来分组和已有位置，v 只取有效内容。随后可以把 a 交给新模式重新划分，也可以单独对 v 做替换。

## 从一条可执行规则看区别

~~~verto
Check s[16] :: [x[4], y[4]@8] => Compare x y x y x y
Compare
    @p @p _ _ _ _ => .
    _ _ $c $c #v #v => *
    _ _ _ _ _ _ => .
~~~

[Projections.vt](../test/examples/Projections.vt) 中的 x 从位 0 开始，y 从位 8 开始。两者起点不同，编译器排除第一条分支。两者都是四位平坦字段，对齐要求相同，第二条的布局约束在编译期通过。生成的机器码只需比较两个字节各自的低四位。输入为 `0xA5F5` 时返回 1，输入为 `0xA4F5` 时返回 0。

| 模式 | 同名要求 | 例子 |
|---|---|---|
| `@p @p` | 基址标识、累计位偏移相同 | 父组和第一个字段可以同址且宽度不同 |
| `$c $c` | 总跨度、各层要求的对齐、子项顺序、相对偏移和递归划分相同 | 平坦八位和两个四位字段组成的组不同 |
| `$(n, _, _) $(n, _, _)` | 只比较总跨度 | 上一行的两种布局都占八位 |
| `#v #v` | 有效叶按串内顺序相同，且两端同时结束 | 分组、填充、位置可以不同 |

单次具名投影须在右侧使用。只检查存在性时可写 `@_`、`$_`、`#_`。缺少所需信息时当前分支失败，后续分支仍可继续匹配。

## 直接解构普通串

以下是 [ProjectFields.vt](../source/Library/ProjectFields.vt) 中的辅助规则。可以把它们追加到布局程序末尾，按需更换规则名。

~~~verto
Site @p => p
Cell $c => c
Form #v => v

Offset @(_, n) => i32 n
Size $(n, _, _) => i32 n
Alignment $(_, a, _) => i32 a
~~~

- `@p` 匹配 `(base, offset)`。当前物理入口用 `a0` 标记基址，第二项为从它算起的位偏移。`@(_, n)` 取偏移，`@(b, _)` 取基址标识。字段宽度后的 `@3` 仍指相对父组的起点。
- `$c` 匹配 `(width, alignment, children)`。总跨度含填充，第二项是声明要求的对齐。每个子项为 `(relativeOffset, childCell)`。叶子的子项为空串，纯填充组用 `(())` 区分。空隙和尾部填充由子项边界与总跨度确定。
- `#v` 匹配有效叶。空结果为 `()`，单叶为该原子，多叶为一层串。`#(lo, hi)` 要求恰好两个有效叶，`#(u, u)` 还要求两叶相等。

~~~verto
Read s[16] :: [a, x[9]@3, b] => Offset x
Offset @(_, n) => i32 n
~~~

结果为 3。将辅助规则改为 `Size $(n, _, _) => i32 n`，并将入口右侧改成 `Size x`，结果为 9。[ProjectSize.vt](../test/examples/ProjectSize.vt) 先用 `Cell $c => c` 取出完整三项串，再交给 `Size (n, _, _) => i32 n`，结果相同。`i32` 把描述里的十进制原子编码为 32 位。没有显式编码的数字原子保留其拼写，不自动取得位宽。

~~~verto
Read s[16] :: [a[3], 5, b[8]] => Pick s
Pick $(_, _, (_, (q, _))) => i32 q
~~~

结果是 8。第二个字段从相对偏移 8 开始，五位填充只在子项之间留下空隙。将 `5` 改成 `_[5]` 时会多出一个匿名字段，Form 也多五位。若改成 `[5]` 则多出一个纯填充组，Form 仍为十一位。后两种写法都不满足示例恰好两个子项的模式。详见[位置、大小、对齐与填充](placement.md)。

### 显式参数与布局声明

[Core](../../../../document/syntax.md#core-中显式提供空间) 由调用者提供 `(site, cell, content)`。[读取器](../../Reader/source/Pattern.vt) 把 `@(_, p)` 展开为 `((_, p), _, _)`，把 `$(n, _, _)` 展开为 `(_, (n, _, _), _)`。直接绑定 `@p` 或 `$c` 时仍检查相应的二项或三项结构。要取第三项的有效内容写 `(_, _, #v)`。对整个实参使用 `#v` 会取出描述里的叶子。

布局入口根据已解出的切点和输入绑定生成投影。它可以得到相同结构的普通串，并将其交给[同一组辅助规则](../../../../test/examples/Context.vt)。描述位置的串本身没有写回位置。

## 从声明到替换

以 `s[16] :: [lo[3], 5, hi[8]]` 为例。按输入位置将变量重命名为 a 到 p，给匿名规则取名为 Cut，得到下列等价写法。

~~~verto
Cut a b c d e f g h i j k l m n o p => ((a,b,c),(i,j,k,l,m,n,o,p))
~~~

[Selector.vt](../source/Matching/Selector.vt) 实际生成 `((), lhs, rhs)`。两侧都只含配对 `P`、变量 `V` 和空串 `()`。d 到 h 在左侧占五个位置，右侧没有引用它们。将 5 换成 `_[5]`，右侧多出一组 `(d,e,f,g,h)`。内部变量名按序号加一编码成非空二进制串。只用空组计数会让所有名称在 Core 的叶序列比较中相等。

[Substitute.vt](../source/Matching/Substitute.vt) 对物理输入直接取右侧，因为每个变量都代入自身。对已取出的内容则用同一条规则调用 `Execute`。组的完整实参保留原始次序与填充。固定乘积的起点和跨度可以直接从选中的变量恢复。两者都保留声明要求的对齐，例如 `x[8 8]` 与 `r[8 1]` 可以读取相同的八位，`$(_, a, _)` 仍能分别得到 8 和 1。开放尾部只知道起点，不能枚举一个假定的终点。

### 重划分使用哪一个实参

~~~verto
Read s[16] :: [x[16]] => Use Form(x)
Form #v => v
Use r :: [a[3], 5, b[8 8]] => Again r
Again [lo[8], hi[8]] => lo
~~~

`Form(x)` 保留十六个有效位。`Use` 用新的模式划分这十六位，r 仍绑定完整实参。`Form(r)` 只取其中十一位。输入 `0x0000` 与 `0x0008` 时，r 都无物理起点，布局相同，`Form(r)` 也都是十一个零。`Again r` 再从原十六位取低字节，分别返回 0 和 8。若改成 `Again Form(r)`，十一位不足以匹配两个八位字段。

新提取的 Form 从逻辑偏移 0 开始。原字段保留自己所在串的左侧偏移，逻辑位置会影响对齐。

~~~verto
Read x[8] => Start Form(x)
Form #v => v
Start [b[2]@1] => Turn b Form(b)
Turn old r[2] => (Grab(old), Grab(r))
Grab [z[1 2]] => z
~~~

old、r 都看见输入位 1 和 2。old 从逻辑偏移 1 开始，第一个满足两位对齐的字段位于输入位 2。r 从新串起点开始，第一位已满足对齐，对应输入位 1。输入 2 时结果为 2，输入 4 时结果为 1。两次读取都不会产生写回目标。

## 区间与匹配失败

设 x、y、z 为依次相邻的三个八位物理字段。

| 参数 | `@_` | `$_` | `#_` | 依据 |
|---|---|---|---|---|
| `(x,y)` | 成功 | 成功 | 成功 | 首尾相接，整个范围从 x 开始 |
| `(x,z)`、`(y,x)`、`(x,x)` | 失败 | 成功 | 成功 | 间隔、倒序或重复引用，不能借用首项地址 |
| `(x,(),y)` | 失败 | 成功 | 成功 | 独立空项没有物理区间 |
| `Form(x)`、`(*.)` | 失败 | 成功 | 成功 | 有限位串，没有物理根 |
| `19` | 失败 | 失败 | 成功 | 单个未编码原子 |
| 连续的开放尾部 | 成功 | 失败 | 失败 | 只有起点，还没有有限边界 |

父组可以包含前导、内部和尾部填充。父组自己的完整区间仍有起点。把其中的有效字段单独取出再拼接，若跨过填充，拼出的串就没有连续区间。位置判定不受单个机器寄存器位数限制。

## 执行路径

1. [Pattern.vt](../source/Reading/Pattern.vt) 读取前缀与后面的模式。[Bounds.vt](../source/Space/Bounds.vt) 和 [Placement.vt](../source/Space/Placement.vt) 解出字段切点、容量与对齐要求。声明要求的对齐与 [map 的实际保证](../source/Report.vt) 分开计算。
2. [Compile.vt](../source/Compile.vt) 把固定入口的划分交给 `Reduce`，辅助规则对原绑定重划时也走这条路径。只在查询位置或布局时，[Projection.vt](../source/Matching/Projection.vt) 才从绑定范围和声明构造相应的描述。
3. Core 解释器和布局入口共用 [Match.vt](../../Evaluator/source/Match.vt) 和 [Apply.vt](../../Evaluator/source/Apply.vt)。`Match` 先绑定出现位置，再解构投影结果。`Unify` 负责首次绑定与后续比较。匹配失败时，下一分支从自己的局部环境开始。选定规则后，右侧每一项读取同一份原绑定，配对和递归调用都在共享规则中求值。原生 Core 编译器在 [Apply.vt](../../Compiler/source/Tree/Apply.vt) 将捕获得到的访问路径代入右侧。
4. 常量和已证实相同的输入位在编译期就能比较。[布局工程](../Project.vt) 把局部比较和求值分支排在共享的默认规则之前。需要读取输入才能确定的条件会中断当前求值，由 [Branch.vt](../source/Emission/Branch.vt) 生成机器分支。选择共同内容的读取来源不会授予写回位置。
5. 最终显式更新按原绑定确定目标。无写入来源的目标、重复或相交的目标都会被拒绝。机器后端按目标边界保护填充和未选位。部分写入没有原子性保证。详见[共同内容与原始位置](content.md)。

## 复现

从仓库根目录执行以下命令。

~~~sh
make build/map.elf
build/run build/map.elf <source/Language/Layout/test/examples/Projections.vt
make test SCOPE=source/Language/Layout/test/test_projection.py
make test SCOPE=source/Language/Layout/test/test_composition.py
make test SCOPE=source/Language/Layout/test/test_substitution.py
make test SCOPE=test/test_selector.py
make test SCOPE=test/test_context.py
make test SCOPE=test/test_space.py
~~~

[test_projection.py](../test/test_projection.py) 覆盖同址不同宽、同宽不同分组、非连续串和无址重划。[test_composition.py](../test/test_composition.py) 覆盖片段拼接、递归分组、填充保留和三次 Form 捕获的六种排列。[test_substitution.py](../test/test_substitution.py) 检查重划分的逻辑起点、纯构造、别名与显式写回。完整自举与回归命令见 [README.md](../../../../README.md)。

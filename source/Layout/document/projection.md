# Verto 的 Site、Cell 与 Form

同一次匹配可以保留命中的对象，另取它的起点、大小、布局或有效位。四种写法都把结果交给普通模式匹配。若所需信息不可用，当前分支匹配失败。

## 从一条可执行规则看区别

~~~verto
Check s[16] :: [x[4], y[4]@8] => Compare x y x y x y
Compare
    @p @p _ _ _ _ => .
    _ _ Layout(c) Layout(c) #v #v => *
    _ _ _ _ _ _ => .
~~~

`source/Layout/test/examples/Projections.vt` 中的 x 从位 0 开始，y 从位 8 开始。两者起点不同，第一条分支在编译期排除。两者都是四位平坦字段，对齐要求相同，第二条里的 Cell 判断在编译期通过。生成的机器码只需比较两个输入字节各自的低四位。输入为 `0xA5F5` 时返回 1，输入为 `0xA4F5` 时返回 0。高四位都不会参与比较。

| 模式 | 同名要求 | 可用的反例 |
|---|---|---|
| `@p @p` | 基址标识、累计位偏移相同 | 父组和第一个字段可以同址且宽度不同 |
| `Layout(c) Layout(c)` | 总宽度、各层要求的对齐、子项顺序、相对偏移和递归划分相同 | 同为八位的平坦字段和两个四位字段组成的组不同 |
| `$n $n` | 只比较总位数 | 前一行的两个八位字段在此处可匹配 |
| `#v #v` | 有效位按串内顺序逐位相等，且两端同时结束 | 分组、填充、位置可以不同 |
| `a :: #v`、`a :: Layout(c)`、`a :: @p` | a 留下这次命中的原对象，另一名称绑定投影结果 | 写回 a 保持本次命中的边界，v 不继承 a 的写入位置 |

## 普通串怎样参与替换

下列三条是 `source/Layout/source/ProjectFields.vt` 中的用户规则。三个规则名可以更换。对原对象选择哪项信息由左侧写法决定。

~~~verto
Site @p => p
Cell Layout(c) => c
Form #v => v
~~~

`@p` 产生 `(base, offset)`。当前入口只有一个基址，用 `a0` 作为标识，第二项为从它算起的位偏移。`Layout(c)` 产生 `(width, align, children)`。`$n` 与 `Layout((n, _, _))` 约束相同，只取这个布局的总位数。每个子项为 `(relativeOffset, childCell)`。叶子的子项为空串，完全由填充构成的组用 `(())` 区别。子项之间和总长以内剩余的区间确定填充。`#v` 产生按位排列的有效内容。零位、单个位和多位分别可按空串、Bit 和平坦串使用。

~~~verto
Read s[16] :: [a, x[9]@3, b] => Offset Site(x)
Site @p => p
Offset (_, n) => i32 n
~~~

这份样例返回 3。将最后两条换成 `Size $n => i32 n` 并把入口右侧写成 `Size x`，返回 9。`i32` 显式地将描述里的十进制记号编码为 32 位数。用普通模式还能进一步拆开子项。

~~~verto
Read s[16] :: [a[3], 5, b[8]] => Pick s
Pick Layout(c) => Second c
Second (_, _, (_, (q, _))) => i32 q
~~~

结果是 8。第二个有效字段的相对偏移来自子项表，五位填充没有变成字段。下面这条规则把相同布局应用到一个已经取出的 Form 上。

~~~verto
Read s[16] :: [x[16]] => Use Form(x)
Use r :: [a[3], 5, b[8 8]] => Size r
Form #v => v
Size $n => i32 n
~~~

`Size r` 得到 16，`Size Form(r)` 得到 11。b 的对齐要求仍是 8。对 r、a、b 使用 `@_` 都会失败。当前划分提供的是相对位置，无法从这次划分推断一个物理基址。若要原地改写，须保留原对象。

## 匹配过程

| 阶段 | 实现 | 源码 |
|---|---|---|
| 读入模式 | `Template` 把 `a :: #v` 读为带标签的投影。大小约束使用布局三元组的第一项。未给对象命名时，`Numbered` 分配私有名称 | `source/Layout/source/Pattern.vt` |
| 保留原对象 | `Match` 在解构前绑定原对象，`Evaluate` 从同一张表取值。父组可以保留从子项无法恢复的前导填充、总长和对齐 | `source/Layout/source/Match.vt` |
| 统一检查 | `Observe` 得到有限描述，`MatchProjection` 把结果交给 `Match`。`Unify` 绑定新名称，重复时用 `CompareLists` 比较有效位，用 `SameTree` 核对位置和布局描述 | `source/Evaluator/source/Match.vt`、`source/Layout/source/Projection.vt`、`source/Exact/source/Compare.vt` |
| 检查命名模式 | `FieldTree` 取得可用的树，`NamedField` 显式比较宽度和递归边界。共同 Form 只保留有效位 | `source/Layout/source/Projection.vt` |
| 重划分 | `Recut` 复用宽度检查、`PlanWidths`、`Expose` 和 `Match`。原始有址字段和已取出的 Form 都可以按新布局处理 | `source/Layout/source/Placement.vt` |
| 定位 | `Located` 保存起点、宽度、对齐要求、来源和子树。`PayloadAt` 到达叶子时才确定读输入区间还是截取已有内容 | `source/Layout/source/Placement.vt`、`source/Layout/source/Image.vt` |
| 判定连续性 | `Interval` 检查相邻区间能否首尾相接。连续 128 位也有 Site。重排、重复或跳过中间字段拼出的串不能借用首项地址 | `source/Layout/source/Projection.vt` |
| 对齐 | 求解器分别保存要求和实际保证。布局描述只取要求，布局表显示保证。同一布局放在不同位置可获得不同保证 | `source/Layout/source/Placement.vt`、`source/Layout/source/Report.vt` |
| 查询 | `Size`、`Alignment`、`Offset`、`SameSite`、`SameCell`、`SameSize`、`SameForm` 均是可直接追加到程序末尾的普通规则 | `source/Layout/source/ProjectFields.vt` |

## 保留哪些区别

1. **来源与观察。** 同一串有效位可能出现在两个起点，也可能经过拼接而没有单一地址。仅凭有效位不能还原地址、字段边界或布局意图。`Project`、`Observe`、`Interval`、`Outline`、`Image` 负责选择和构造要匹配的串。它们用 Verto 源码表达，没有增加宿主回调。
2. **有限描述。** 已有布局只沿子树遍历到 Bit 或空串。位置和布局描述中的基址、十进制记号是编译期原子。没有显式编码或放置时，它们没有隐含的机器位宽和地址。再次请求不可用的投影会让当前分支失败。编译器无需为每个描述再分配一个描述。对已知位置的父组，完整范围包含前导、内部和尾部填充。对物理区间显式重划可选取这个范围。取 Form 后再划分只会看到有效位。
3. **待运行时决定的相等。** 两个不同位置可能存着相同内容。两段 `Slice` 由 `CompareLists` 逐段验证。`Branch.vt` 只为未决条件生成判断。成功后 `JoinBits` 逐位优先选常量，否则选最小输入位置。它影响取数指令，不能给 v 产生写回权限。不同参数排列允许产生不同的判断顺序。
4. **匹配边界。** `MatchItem`、`MatchGroup` 保留参数个数和组边界。`FlatDigits` 允许明确给出的平坦位常量覆盖一个已限定的字段，`Fields` 限定能按行比较的叶子。显式嵌套的普通模式仍逐层解构。九位字段按五位和四位分开时，平坦常量仍能比较整个字段。
5. **静态检查和机器访问。** `IndexProjection`、`MarkShared`、`CheckTies` 共用一套名称检查。同一名称不能混用不同投影。单次具名投影须在右侧使用，仅检查存在性可用 `@_`、`Layout(_)`、`$_`、`#_`。`Bounds.vt` 和 `Placement.vt` 仍检查容量、重叠、对齐。`Transfers.vt` 按可用的 8、16、32、64 位事务生成访存。`Diff`、`Schedule` 负责保留旧值和保护未选中的位。部分写入没有原子性保证。
6. **写回。** 只有最终结果保留 `s{...}` 的显式目标才会安排写回。直接返回 `s` 或构造同形串都只返回有效内容。嵌套更新和尾调用的区别见[共同内容与原始位置](content.md)。

## 空间和填充

| 写法 | 用途 |
|---|---|
| `x[9]@3` | 宽度 9，起点距所在组 3 位，位置从 0 算起 |
| `x[9 8]` | 宽度 9，要求按 8 位对齐。起点由求解器确定 |
| `[a[3], 5, b[8]]` | 在两个字段之间留出五位填充。跳过这些位，局部替换保留原值 |
| `[a[3], _[5], b[8]]` | 五位匿名字段参与 Form |
| `[c]` | 只有一个成员的空间组 |
| `Layout(c)` | 在辅助规则中匹配完整布局 |

空格拼接布局片段，逗号保留独立成员。单独写 `5` 是填充，写 `[5]` 则是包含五位填充的组。前者在父组的子项表里留下间隙，后者在表中占一个子项。两者都不贡献有效位。更多例子见[位置、大小、对齐与填充](placement.md)。

## 验证

从仓库根目录构建并运行布局相关检查。完整依赖和自举流程见仓库根目录的 `README.md`。

~~~sh
make all
build/run build/map.elf <source/Layout/test/examples/Projections.vt
make test-layout-projection test-layout-composition
~~~

`test_projection.py` 覆盖同址不同宽、同宽不同分组、非连续串、无址重划和命中后只修改指定位置。`test_composition.py` 覆盖片段拼接、递归分组、填充保留和三次 Form 捕获的六种参数排列。`make verify` 另行自举 Core，使用重建的 Core 编译布局工具，再逐字节核对样例机器码。

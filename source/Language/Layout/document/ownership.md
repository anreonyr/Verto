# 一次匹配之后，哪些信息还要留下？

~~~verto
Read s[24] :: [n[8], data[16] :: [lo[3], 5, hi[8]]] => Where hi
Where @(_, p) => i32 p
~~~

data 从 s 的第 8 位开始，hi 从 data 的第 8 位开始。因此返回 16。只数 data 的有效位，hi 前面却只有三位。把中间的 5 改写两次，可以把位置、有效序号和分组分开观察。

| 中间的写法 | map 在位 11 处报告什么 | hi 的物理偏移，分别相对 s 和 data | hi 在 Form(data) 中的起点 | 有效位数 | data 直接子项数 |
|---|---|---|---:|---:|---:|
| `5` | 五位空隙 | 16、8 | 3 | 11 | 2 |
| `_[5]` | 五位匿名字段 | 16、8 | 8 | 16 | 3 |
| `[5]` | 五位匿名组，内部有五位空隙 | 16、8 | 3 | 11 | 3 |

## 分别恢复值、区间和原绑定

对有限纯 Bit 树，保留空结构、配对方向和每个叶子的位置，再按叶序填回恰好足量的 Bit，就能唯一恢复这棵树。见 [Shape 和 Restore](../../../Library/Structure/README.md)。给 Shape 传的是哪个值，就观察哪个值的分组。取 Form 后再调用 Shape，已经丢掉原分组。实验没有增加新的投影符号。

- **结构边界。** `(* : .)` 和 `(*, .)` 的右子树分别是 Bit 和单项串。两者的 Cell 都可以描述两个一位字段。沿右边枚举同级项时，列表的每个配对都消耗一项，只有项内的子树才展开下一层。显式末尾的 Bit 也贡献一项。反过来，仅凭两个相邻字段无法还原原始括号。
- **父组跨度。** `s[8] :: [a[3], 5]` 与 `s[16] :: [a[3], 13]` 的有效位位置都是 0、1、2。父组终点可能为 8，也可能为 16。知道父组和各直接子项的边界后，才能用区间差恢复这一层的空隙。纯填充子组有独立边界，子项标记为 `(())`，叶子的标记为 `()`。
- **原始输入。** `03 00 00` 和 `03 08 00` 的差异位于 data 的第 3 位。中间为 `5` 或 `[5]` 时，Shape 和 Form 都无法提供这一个 Bit。对原 data 重新划分为两个字节，低字节分别为 0 和 8。三种划分下，`s{lo => ***}` 分别得到 `03 07 00` 和 `03 0F 00`。只写入第二个字节，旁边五位仍各自保持原值。
- **位置和权限。** `(lo,hi)` 的两个子项跨过空隙，组合值的 Cell 宽 11，逻辑偏移为 0 和 3，却没有连续 Site。已有物理来源的单独字段仍然可以读。把描述作为数据重建，不会凭空产生写入目标。连续的开放尾部只有起点，在确定终点之前不构造有限 Cell，也不枚举它的 Form。

## 为什么保留声明要求

| 信息 | 建立时机 | 消费者与可见结果 |
|---|---|---|
| 声明要求 | [Bounds](../source/Space/Bounds.vt) 的 Minimum 取显式要求，缺省为一位。Required 递归汇总子项和父项要求 | [Placement](../source/Space/Placement.vt) 的 ValidateAlignment 检查实际起点。要求跟随绑定，`$(_, a, _)` 读取该层的 a |
| 放置偏好 | Preferred 在缺少显式要求时优先按八位或更大的嵌套要求放置 | UseSite 先检查是否留得下后续字段。放不下时退回硬要求。固定位置不参与偏好选择 |
| 位置保证 | 入口基址保证 A 至少为八位，并满足整个记录的要求。Guarantee 按累计偏移 p 取 gcd(A,p) | [Report](../source/Report.vt) 报告这一列。[Transfers](../source/Storage/Transfers.vt) 结合基址保证、实际位移和允许触及的字节选择访存宽度 |

`[a[3], b[8]]` 放在 16 位中时，b 可以从位 8 开始。放在 11 位中时，b 从位 3 开始。位置保证分别为 8 和 1，两次声明要求都是 1。若写 `b[8 8]@3`，固定位置与八位对齐冲突，编译失败。类比 [Rust 的 C 表示和 packed](https://doc.rust-lang.org/reference/type-layout.html#the-alignment-modifiers)，父组对子项的放置会影响项间空隙，不能据此推断子项内部的划分。Verto 可以用普通串的整除和余数检查显式要求。默认按八位放置和实际访存宽度属于目标选择，无须再给每棵树附加一项自然对齐。

同址同宽的 `x[8 8]` 重新匹配 `r[8 1]`，声明要求从 8 变为 1。同址匹配成功，`$c $c` 匹配失败。把这个例子嵌套一层也成立。

~~~verto
Data :: [a[8], b[32 32]]
Read s[128 32] :: [u[64], v[64]] => SameCell View(u) View(v)
View r :: Data => r
SameCell $c $c => *
SameCell _ _ => .
~~~

两次调用分别绑定 a、b。两个 b 的累计起点分别为 32 和 96，各要求 32 位对齐。两个 View 的 Cell 相同。另用 `[a[8], b[32 1]@32]` 重划 u，b 的实际位置不变，嵌套要求改变，因此新的 Cell 和 View(u) 不同。

[对照规则](../test/test_ownership.py) 用 Space 逐层留下宽度、相对偏移和子项，用 Need 同步取出每个出现位置的要求，再由 Recover 重组。显式 Core 三项串也能执行这些规则。若只比较空间划分，直接比较 Space 的结果即可。若还想保留完整投影的可观察行为，移出对齐后依旧需要逐项关联声明要求。实验中的 Need 为每一层又建了一份子项列表。现行做法把要求留在原绑定里，查询时生成完整 Cell，省去长期维护另一棵树的工作。

## 从源码追踪存储与临时构造

| 规则 | 输入与保留期限 |
|---|---|
| [Selector](../source/Matching/Selector.vt) | 按物理切点生成普通模式与结果。空隙对应只在输入侧出现的变量。选择完成后无需把选择规则附在结果上 |
| [Annotate](../source/Matching/Substitute.vt) | 固定乘积保留要求和已选树。组另留按原顺序排列的全体实参，含当前未选中的位。嵌套的组可重复保存覆盖同一区间的变量列表，成本随各组跨度之和增长 |
| Originals | 组直接用原实参。固定乘积按需用 Free 展平。重划分与位置查询共享这一来源 |
| ProductTree | 命名类型的结构核对和机器操作数构造仍按需使用宽度树。普通 Cell 查询已无需它 |
| [Interval](../source/Matching/Projection.vt) | 从原变量读累计起点并检查组合的连续性。没有来源的构造值无法借逻辑偏移获得 Site |
| Outline 与 PlacedRows | 只在观察 Cell 时构造描述。放置过的组按完整实参数取跨度，子项起点减去父组起点得到相对偏移 |
| DenseRows | 逐项读取子树返回的跨度，累计兄弟偏移，返回终点及子项描述。父组复用返回的跨度，开放或未定宽子项使整组无法投影 |

这些是编译或求值时的绑定与临时值。不会要求最终 RV64I 每次读写都在用户内存中保存一棵 Cell 树。

## 计数和复验

用 n 个 Bit 递归构造左侧不断加深的二项组。第一棵树是 Bit，每次把前一棵树作为左项，再加一个 Bit 作为右项。每层有两个配对、一个末尾空串和一个新 Bit，共有 `4n − 3` 个结构节点。仅计一次顶层固定乘积的描述查询，忽略根部的绑定标签。

1. 原先的 ProductTree 遍历 `4n − 3` 个节点，并为每个节点临时构造 Fixed。TreeRows 再遍历一次，另有 Free 和叶子计数。
2. 首次删除宽度树后，Footprint 在根部遍历 `4n − 3` 个节点，各层又计算一次两个子项的跨度。额外访问量为 `2(n − 1)²`。消除临时树并没有消除重复遍历。
3. 现在每个分组和叶子只产生一次 Outline，共 `2n − 1` 次。每个分组的 DenseRows 分别读取两项及末尾空串，共 `3(n − 1)` 次。每个 Bit 只向 Footprint 查询一次。返回的 `(width : descriptor)` 用完后只留下描述。这里统计结构访问次数。宽度仍用一元串表示，偏移累加、十进制转换、内存分配与词法处理都另有成本。

下表的每格为一次完整 mixed 编译的客体指令数和堆字节数。以 [6dc1633](https://github.com/anreonyr/Verto/commit/6dc16337ea61af8e65c6635d366bdb60986c302f) 为对照，只替换 Projection.vt。第一列实现已经去掉宽度树。两种实现对同一输入输出相同的八字节程序。数据用于隔离这一次改动，整合其他读取器和宽度规则后的构建会有不同的总数。

| 输入 | 重复计宽 | 子项返回跨度 |
|---|---:|---:|
| 平铺 32 位 | 6,338,027 / 3,208,296 | 6,090,882 / 3,048,696 |
| 左嵌套 32 位 | 13,232,209 / 7,131,360 | 8,630,764 / 4,470,120 |
| 左嵌套 64 位 | 47,817,767 / 27,748,968 | 20,321,442 / 10,704,240 |

在仓库根目录运行测试，再比较输出中的 steps 与 heap。下面脚本也可在上述对照版本的独立目录执行。复核表中的第二列改动时，只把本版 Projection.vt 的单遍实现移植到对照版本，并沿用该版本的 Key 拼写。

~~~sh
make test SCOPE=source/Language/Layout/test/test_ownership.py
make test SCOPE=source/Language/Layout/test/test_intervals.py
make test SCOPE=source/Language/Layout/test/test_substitution.py
make build/mixed.elf
python3 - <<'PY'
from subprocess import run
for n in (32, 64):
    row = '(' + ','.join(['Bit'] * n) + ')'
    deep = 'Bit'
    for _ in range(n - 1):
        deep = '(' + deep + ',Bit)'
    for tree in (row, deep):
        src = f'Bit :: .\nBit :: *\nUnit :: {tree}\nRead s :: Unit => Width s\nWidth $(n,_,_) => i32 n\n'
        print(n, 'flat' if tree == row else 'nested', flush=True)
        out = run(['build/run', 'build/mixed.elf'], input=src.encode(), capture_output=True, check=True)
        print(out.stdout.hex(), out.stderr.decode().strip())
PY
~~~

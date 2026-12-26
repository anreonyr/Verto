# 输出是对结果串的两种观察

[问题 #30](https://github.com/anreonyr/Verto/issues/30) 的最小反例是 `(256,999)` 和 `(999,256)`。在 `e54b9b5` 上，两者都成功写出 `00 01`。再把无关声明 `Unused ~ => (999,256)` 放在 `Main` 前面，`(65,007)` 的输出会从 `41 00` 变成 `41 02`。程序观察到了常量的驻留次序。

## 从 Serialize 到字节串

[解释器](../source/Language/Interpreter/source/Main.vt) 已经用普通规则完成了展示。`P` 表示配对，`K` 携带原子的内部拼写。

~~~verto
Serialize
    ~ => ~
    (?P,(?K,text),rest) => Cat (text,((10) Serialize rest))
~~~

外层每次拆一对，头必须是原子，尾继续匹配，只有空串结束。每个原子的拼写后面接一个 LF。这个过程不解释十进制数。`007` 仍有三个字符，直接返回局部声明 `!Tag` 得到的则是内部 Key 的编码，可能含零字节。

原生输出保留相同的外层递归，把对头的观察换成一个有限关系。

~~~verto
Output
    ~ => ~
    (x : xs) => (Byte x : Output xs)
~~~

`Byte` 有且只有 `Byte 0 => 0` 至 `Byte 255 => 255` 这 256 条子句。按原子精确匹配，没有默认子句。[对照测试](../source/Language/Compiler/test/test_output.py) 展开这些子句，送入实际解释器，逐例检查投影后的文本与原生程序的原始字节。直接解释原程序还会单独检查一次展示结果。

| 结果 | 解释器展示 | 原生输出（十六进制） |
|---|---|---|
| `~` | 成功，空 | 成功，空 |
| `(65,0,255)` | 三行 `65`、`0`、`255` | `41 00 FF` |
| `(1,007)`、`(65,-1)`、`(65,-0)` | 保留原拼写 | 失败，空 |
| `(256,999)`、`(999,256)` | 按原次序展示 | 失败，空 |
| `(65,*)`、`(65,.)`、`(65,Tag)` | 保留 Bit 或已声明名称的拼写 | 失败，空 |
| `(65,!Tag)` | `65` 和局部 Key 的内部编码，各接 LF | 失败，空 |
| `65`、`(~)`、`(65,(*))`、`(65 : 66)` | 失败，空 | 失败，空 |
| `(65,Fail 0)`，仅有 `Fail 1 => 0` | 失败，空 | 失败，空 |

`(65 : ~)` 与 `(65)` 是同一个串。`(~)` 有一项，而空串本身不能充当一个字节。`*` 和 `.` 也没有到 `1` 和 `0` 的隐式替换。

## 哪些匹配可以提前做

[ByteNames](../source/Language/Compiler/source/Image/LinkImage.vt) 从 `Bytes ~` 和拼写 `(48)` 出发，每步用 `Count` 前进一格。`Rev digits` 恢复正常位序，恰好枚举 256 个规范十进制拼写。每个原生原子只有两个来源。

1. 源码常量的拼写在链接时已知。`ByteNames` 绑定 `(GetByte,地址)`，`Intern` 只为查找未命中的拼写绑定 `(GetSymbol,地址)`。这些原子仍能匹配、比较和被舍弃。[Lower](../source/Language/Compiler/source/Machine/Lower.vt) 为一个常量只留下一个 `Literal`，`Measure` 计两个包，`PlaceAtom` 依次放入装载指令和地址，各八字节。
2. 标准输入的每项已是一个字节。`Read` 直接选中同一组 256 个驻留位置。输入字节与同值常量具有相同的身份。

字节 `v` 的地址仍是 `0x03000000 + 256 × v`，其他原子从 `0x03010000` 起按首次出现分配。前者的第二个小端字节就是 `v`。后者同一位置仅表示槽号。现在只有通过 `Byte` 关系的项才能使用这一取值方式。

当前链接器另有一项容量限制。`Intern` 用 `Bytes ~` 分配其余常量的位置，每个映像最多容纳 256 个不同的非字节常量。第 257 个会让编译失败，即使它只出现在没有调用的规则中。规范字节使用独立的 256 个位置。

## 哪些匹配必须留到执行时

`Main` 可以根据输入返回不同形状，头和尾也可以是尚未展开的调用。[Runtime](../source/Language/Compiler/source/Machine/Runtime.vt) 在 `+1736` 保存根，逐层展开当前串，按下表分派。

| 已展开的一层 | 匹配外层串，tag +848 | 匹配一项，tag +852 |
|---|---|---|
| 空 | 验证完成，从根开始写出 | 失败 |
| 对 | 保存尾，先检查头 | 失败 |
| 原子 | 失败 | 取共享载荷，检查字节资格，成功才继续尾 |

`OpenCall` 会把一层结果写回原位置。原子通过 `+8` 指向驻留对象，比较可改写 `+16`。字节资格放在驻留对象的 `+24`，字节沿用初始零值，`GetSymbol` 写入拒绝分支偏移 8。共享后的副本仍沿 `+8` 读原对象。没有向普通树增加一个节点种类。

先检查头，再检查尾，遇到第一处不匹配就停。`(256 : Loop ~)` 不必展开无限递归的尾。`Keep (65,Fail 0)` 在 `Keep (x,_) => (x)` 下仍输出 `41`。`Complete` 继续服务于需要整棵树的观察。见[按需观察](../test/test_demand.py)与[显式尾部](../source/Language/Compiler/test/test_pairs.py)。

只有匹配到最终的 `~` 才进入 `Print`。第二遍直接读已展开的原串，输出检查自身保留根和一个待处理尾，共 16 字节，不复制串。延迟调用本身的求值开销另计。规则失配、被要求的调用失败或结果结构非法时，退出码为 1，标准输出为空。外部写操作仍由系统调用完成，设备在写出途中出错时无法撤回已交付的字节。

## 从 V1.1 复核种子

以下步骤在 [V1.2 的工作树](https://github.com/anreonyr/Verto/tree/79306cb52cc588b15b604bf4771b9647d6b960a7) 根目录执行，需要本地历史包含 `e54b9b5`。两次编译都读取 V1.2 的 `source`，第一次由旧生成器装入旧运行时，第二次由过渡编译器装入新运行时。最后才与仓库种子比较。

~~~sh
set -eu
make build/run build/supply
git show e54b9b58ff1f2f17f77ff36103c6221993b7c988:tool/seed.elf > build/v11.elf
build/supply build/v11.elf source core build/stage.src > build/stage.elf
build/supply build/stage.elf source core build/v12.src > build/v12.elf
cmp build/stage.src build/v12.src
cmp build/v12.elf tool/seed.elf
sha256sum build/stage.elf build/v12.elf build/v12.src
make verify
~~~

| 产物 | 字节 | SHA-256 |
|---|---:|---|
| V1.1 种子 | 1,232,928 | `8be1e02860c858f1f972effd429bc707b0115683b36132fec37b2e3f0d908c19` |
| 过渡编译器 | 1,269,216 | `b3b51179c7b1e763fff929074e553e2034c7bb1246d12203f1fb0d04a975e583` |
| V1.2 种子及随后三代 | 1,269,344 | `3521306feab712554363b37a65cc352b1f42d3f5dc62177af33975719dca60cf` |
| 两次编译及随后三代的 Core 输入 | 90,456 | `a339066b6a4c29383516fa60eaa1df1312a6ec7ae4b32e85d599159a644e8acd` |

旧生成器编译新增规则后，过渡编译器增大 36,288 字节。新运行时再增加 32 条四字节指令，首包从 `0x700` 移到 `0x780`。与 V1.1 相比，Core 共增加 36,416 字节。12 个具名目标中，`audit`、`search`、`pairs`、`final` 还直接导入了新增立即数字段的 [Fields.vt](../source/Language/Compiler/source/Machine/Fields.vt)，各增长 10,528 字节，其余八个目标各增长 128 字节。指令目录和历史布局样例保持原值。更早的种子迁移见[空串迁移记录](empty.md)。

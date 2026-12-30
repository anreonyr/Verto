# 机器状态与调用约定

[规则语言](Language.md)允许把一棵树放在 Cell 的位置字段。让这个位置指向实际寄存器或内存时，需要指定目标平台和初始机器状态。在 Windows 和 Linux x86-64 上，编译器分别生成 PE 和 ELF。操作系统直接启动程序，程序从标准输入读取初始状态。同一份机器码可以在不同状态下运行。

## 比较两个寄存器

[Compare.vt](../test/machine/Compare.vt) 将 x5、x6 的内容交给同一条模式。两个内容相等时将 7 放进 x9，其余情况写入 13。

```verto

Platform ~ => [[['R', 5], ['R', 6], ['R', 9]]]
Main [left, right, out] =>
    answer <- Compare [left, right]
    out { # => answer }

Compare [#x, #x] => 7
Compare _ => 13
```

在 Linux 上运行 `./tool/seed-linux-x64 --build` 或在 Windows 上运行 `.\tool\seed-windows-x64.exe --build`。以下 Python 示例借用测试工具构造并读取二进制状态包。

```python
from pathlib import Path
from struct import Struct
from test.host import COMPILER, OUT, SUFFIX, execute, save

def compile_state(path):
    return save(OUT / ("state" + SUFFIX), execute(COMPILER, Path(path).read_bytes()))

bank = Struct("<32Q")
compare = compile_state("test/machine/Compare.vt")
regs = [0] * 32
regs[8] = 0x02000800
for regs[5], regs[6] in [(12, 12), (12, 24)]:
    result = execute(compare, bank.pack(*regs) + bytes(4096))
    print(bank.unpack_from(result)[9])
```

同一程序依次输出 `7` 和 `13`。这里的 x5、x6 和 x9 都是状态包内的逻辑编号。

## 入口

独立源码的入口是 `Main`。[工程](Project.md)的入口由构建目标指定。两者都在**实际定义入口规则的环境**中查找 `Platform`、`Access` 和 `Location`。这些名称可以指向私有规则，也可以通过导入改名取得。共享原子和 `!` 声明的身份不能充当规则。

例如，工程 A 将工程 B 的 `Run` 改名为 `Start` 再导出。选择 `Start` 时使用 B 的平台和映射。B 可以将依赖中的 `Sites` 绑定为 `Platform`，将 `Map` 绑定为 `Access`。A 中的同名规则对这次选择没有影响。

编译器在编译时用空树求出 `Platform` 规则的结果。状态入口获得按位置顺序构造的 Cell 列表。每个 Cell 的 `&x` 是入站位置，`#x` 是该位置的入站内容版本。

| `Platform ~` 的结果 | 入口 |
|---|---|
| `~` | 字节流 |
| 已定义的规则名，如 `Start` | 将工程入口与可调用的服务传给[该规则](Targets.md#服务边界)，由它决定观察顺序 |
| `[~]` | 无入站 Cell 的状态程序 |
| `[[site1, site2]]` | 两个入站位置，使用默认临时寄存器与保护表 |
| `[[site1, site2], [11, 12], [7]]` | 两个入站位置，允许借用 x11、x12，保护 x7 |

入口返回值没有请求格式。旧的二元列表 `[~, ~]` 不是有效的平台声明，诊断为 `E01`。

只有入口环境没有 `Platform` 规则时，才使用该环境内 `@Registers [a, b]` 模板的字段个数来选择默认入站寄存器。显式返回 `~` 就选定字节流，显式平台求值失败也不会转用模板。默认寄存器依次为 x5、x6、x7、x9、x12 至 x16、x18 至 x27、x11、x1、x3、x4，共 23 个。字段名称不影响映射。两种声明都没有时进入字节流模式。入口选择见 [Platform.vt](../Compiler/Target/ABI/Platform.vt)。

状态入口可返回一个 Cell、一串 Cell、空结果 `~` 或多阶段结果。返回的 Cell 指定要满足的最终内容。只保留位置、丢弃内容或覆盖不会再使用的旧值，都不要求读取原来的数据。

## 从 Site 到物理位置

位置按以下顺序解释。

1. 声明了 `Access` 时，读操作传入 `['r', site]`，写操作传入 `['w', site]`。
2. 只声明了 `Location` 时，传入 Site 本身。
3. 两者都没有时，直接解释 Site 的树结构。

只在需要解释位置时求值选中的映射。选定 `Access` 后，即使未命中也不会再尝试 `Location`。未命中和显式返回 `~` 都表示缺少映射。需要保留其余默认映射时，可以在末尾添加 `Location s => s`。逻辑 Site 仍按完整树匹配。两个不同的 Site 可以映射到同一个机器位置。

[Access.vt](../test/machine/Access.vt) 把空树作为一个位置。从这里读取四字节旧内容，零扩展后交给 x6。同时把 x5 的八字节内容写回原地址。

```verto

Platform ~ => [['p', 'q', ~], [7, 12], [7]]
Access ['r', 'p'] => ['R', 5]
Access ['w', 'q'] => ['R', 6]
Access ['r', ~] => ['M', -8, 4]
Access ['w', ~] => ['M', -8, 8]
Main [input, result, memory] => [Copy [result, memory], Copy [memory, input]]
Copy [dst, src] => Cell { &dst #src }
```

| 位置描述 | 目标含义 |
|---|---|
| `['R', n]` | 通用寄存器 xn 的 64 位字 |
| `['M', k, w]` | 相对 x8 的有符号位移 k，宽度 w 字节 |
| `['D', address, w]` | 绝对地址表达式，宽度 w 字节 |
| 在末尾追加 `'r'` 或 `'w'` | 只读或只写。例如 `['M', 0, 8, 'r']` |

未附加权限时允许读写，仍受寄存器与地址约束。寄存器号、静态位移和宽度使用十进制拼写。详见 [Access.vt](../Compiler/Machine/Access.vt) 和 [Location.vt](../Compiler/Target/ABI/Location.vt)。

## 内容版本与阶段

入站内容按无符号十进制名称匹配。`#5` 可匹配字值 5，`#05` 的名称与它不同。编译器在确实需要比对未知内容时生成机器分支。

作为结果 Cell 的内容，平台还接受十进制常数、1 至 64 位高位在前的位串、`['+', a, b]` 和 `['?', site]`。常数范围为 −2⁶³ 至 2⁶⁴−1，加法按 2⁶⁴ 取模。`['?', site]` 重新读取当前阶段开始时的机器值。这些树在普通规则中仍可按原结构匹配。

同一批次内所有右式读取更新前的值。`[';', batch, next]` 先完成 batch，再处理 next，后者可以继续分阶段。下面的程序将 `'p'` 所在寄存器改为另一个地址，再同时要求旧内容和重新寻址得到的内容。保存为 `PointerRead.vt`，第一行留空。

```verto

Platform ~ => [['x', 'p', 'q', 'a', 'b']]
Location 'x' => ['D', ['?', 'p'], 8]
Location 'p' => ['R', 5]
Location 'q' => ['R', 6]
Location 'a' => ['R', 7]
Location 'b' => ['R', 9]

Main [x, p, q, old, now] =>
    before <- #x
    changed <- p { # => #q }
    after <- ['?', 'x']
    [';', [changed], [old { # => before }, now { # => after }]]
```

沿用上面的 Python 变量。

```python
pointer = compile_state("PointerRead.vt")
regs[5], regs[6] = regs[8], regs[8] + 8
memory = bytearray(4096)
memory[2048], memory[2056] = 17, 34
result = bank.unpack_from(execute(pointer, bank.pack(*regs) + memory))
print(result[7], result[9])
```

| 观察 | 地址 | 结果 |
|---|---|---|
| `before` 是入站的 `#x` | x5 改写前的 `0x02000800` | x7 得到 17 |
| `after` 在第二阶段观察 `'x'` | x5 改写后的 `0x02000808` | x9 得到 34 |

虽然两处内存都没有被覆盖，旧地址所依赖的寄存器已经改变。[Snapshot.vt](../Compiler/Machine/Snapshot.vt) 递归检查后续观察涉及的内容和寻址依赖，在需要时提前保留旧值。若只保存指针，后续按该指针读取的内容仍由读取时的阶段决定。另见 [Pointer.vt](../test/machine/Pointer.vt) 和 [Versions.vt](../test/runtime/Versions.vt)。

## 寄存器和内存窗口

| 资源 | 约定 |
|---|---|
| x0 | 恒为 0，只读 |
| x2 | 保留 |
| x8 | 内存窗口中心 `0x02000800`，只读，由调用者初始化，程序在入口校验 |
| x10、x17 | 运行检查与退出，成功退出时分别为 0 和 93 |
| x28、x29 | 最终批次前两个槽位为寄存器时，分别记录相应内容 |
| x30、x31 | 记录相同槽位的逻辑寄存器号。缺失或内存槽位无此保证 |
| 其余通用寄存器 | 数据位置，可按使用情况借作临时寄存器 |

默认临时寄存器池依次包含 x11 至 x16、x18 至 x27。默认保护 x7。自定义表覆盖相应默认值。[分配规则](../Compiler/Machine/Resources.vt)排除保留位置、受保护的寄存器和依赖树中已使用的寄存器，并去掉重复项。保护表限制临时借用，程序仍可显式写入受保护的数据寄存器。需要保存未被引用的寄存器时，将它加入保护表或移出候选池。

普通内存窗口为 `[0x02000000, 0x02001000)`，共 4096 字节。`M` 的位移范围为 −2048 至 2047。宽度限 1、2、4、8 字节。起始地址须按宽度自然对齐，整个区间必须位于窗口内。小端窄写入取低位，窄读取零扩展。动态访问先检查边界和对齐。

不同位置映射到同一寄存器或重叠内存时，联合写入必须在重叠字节上一致。静态可判冲突在编译期拒绝，动态冲突在该批次的目标写入前退出。已完成批次的效果可以保留。这些约定适用于单线程通用寄存器和普通内存。

[x64 状态包](../Compiler/Target/ABI/X64/Packet.vt) 长 4352 字节，由 32 个小端 64 位字和连续的 4096 字节内存组成。长度、x0 或 x8 不符合约定时，程序退出 1，不输出状态。正常返回或发生已定义的机器错误时，标准输出是完整的同格式状态，x10 为退出状态，x17 为 93。[回归测试](../test/machine/packet.py) 还会对照带访问事件的原生测试版本。RV64I 交叉目标沿用自己的寄存器和内存约定。

## 失败与诊断

普通编译成功时返回 0 并输出目标镜像。语言或平台拒绝时返回 1。要单独检查平台规划，可在源码前放一个值为 2 的二进制字节。下面的两个结果对同一个寄存器要求不同的值。

```python
from test.host import COMPILER, execute

source = b"\x02\nPlatform ~ => [~]\nMain ~ => [Cell { ['R', 5] 1 }, Cell { ['R', 5] 2 }]\n"
print(execute(COMPILER, source).decode())
```

输出为 `E04 overlapping writes conflict`。诊断入口的 `OK` 只表示未发现平台规划错误。语法错误可能更早发生，最终仍要核对普通编译结果和退出状态。

| 编号 | 检查内容 |
|---|---|
| E01 | 平台形状、结果或寄存器表不合法 |
| E02 | 缺少映射或读取未定义 |
| E03 | 权限不足、写入保留位置或保护了必用寄存器 |
| E04 | 静态联合写入冲突 |
| E05 | 没有可用的临时寄存器 |
| E06 | 宽度、地址、对齐或位移无效 |
| E07 | 不支持的字内容或常数溢出 |
| E08 | 已选机器规则耗尽候选 |
| E09 | 动态冲突未解决，诊断入口保留此编号 |

状态程序运行时退出 0 表示成功，2 表示写冲突，3 表示动态地址或对齐违规。运行时选定的错误分支通常以 10 加类别号退出，例如 12 表示未映射，18 表示已选规则耗尽。临时寄存器不足仍在编译期报告。

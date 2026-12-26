# 失败发生在哪条规则

[问题 #32](https://github.com/anreonyr/Verto/issues/32) 中的三个输入只有两处差别。替换是否写回原位置，决定了能否推出等宽。总宽决定了等宽时能否得到整数解。

~~~sh
make diagnostics
printf '%s\n' 'Swap s[24] :: [n[8], a, b] => s{a => b, b => a}' | python3 -B tool/diagnose.py map
printf '%s\n' 'Swap s[24] :: [n[8], a, b] => (b, a)' | python3 -B tool/diagnose.py map
printf '%s\n' 'Swap s[23] :: [n[8], a, b] => s{a => b, b => a}' | python3 -B tool/diagnose.py mixed
~~~

| 输入 | 两个入口共有的事实 | 观察结果 |
|---|---|---|
| 总宽 24，交叉写回 | `n` 占 8 位，`a + b = 16`，`a = b` | `map` 给出 `a` 从位 8 开始、`b` 从位 16 开始，各占 8 位。`mixed` 生成 20 字节 |
| 总宽 24，构造 `(b, a)` | `a + b = 16` | `width-missing`。仅凭顺序无法决定分界，还需一个独立条件 |
| 总宽 23，交叉写回 | `a + b = 15`，`a = b` | `width-conflict`。没有满足这两个条件的正整数位宽 |

最后一条的主位置是 `a`（第 1 行第 22 列）。附注列出 `b`（第 25 列）、总宽 `s[23]`（第 6 列）、头部 `n[8]`（第 16 列）和两次写回（第 33、41 列）。行和字节列从 1 开始计数。去掉两次写回会丢掉等宽的依据，不能据此把 15 自动拆成 7 和 8。

## 入口和通道

`python3 -B tool/diagnose.py 入口 [文件]` 省略文件或传 `-` 时从标准输入读取。成功时标准输出只含原始结果。客体失败时保留退出状态和标准输出，说明写到标准错误。直接调用 `build/run` 仍按原约定打印统计信息。

| 入口 | 输入 | 标准输出 |
|---|---|---|
| `map`、`mixed` | 布局规则 | 有布局方案时 `map` 输出位置表，无布局方案的可执行入口仍生成机器码。`mixed` 输出机器码 |
| `interpret` | 普通源码或首字节为 0 的工程包 | [逐项展示](output.md) |
| `core` | 普通源码或工程请求 | ELF 或原有的工程协议回复 |
| `run` | 普通源码、首字节为 0 的工程包或首字节为 1 的完整构建记录 | 生成的程序实际写出的字节 |

单文件 `core` 和 `run` 直接读规则。工具自动补外部名称行，可用 `--names` 指定内容。`run` 默认给程序空输入，`--input 文件` 可传入任意字节。`run` 要求构建完成，遇到待补充的工程请求会退出并说明。`core` 仍允许调用方继续响应请求。

## 先执行，再解释失败

1. [运行器](../tool/run.c) 只在启用 `VERTO_TRACE=1` 且客体以 1 退出时读取现场。某一条子句的失败地址如果还指向下一条，执行仍然继续。只有最后一个守卫指向 `Die` 时，才记录该守卫及观察者。读取第二项已有的字节最多 256 个，遇到尚未展开的节点立即放弃，不调用 `Open`。这条低层跟踪可含参数字节，仅供调试。
2. [Symbols](../source/Language/Compiler/source/Symbols.vt) 使用同一输入和 `Binary`、`Native`、`Measure`，恢复地址对应的规则和候选序号。标签不写进普通 ELF。解释执行时还需检查 `Fallback` 正在匹配的名字和 `Serialize` 的观察位置。入口或尾调用穷尽规则报 `no-rule`，为外层匹配或结果项所要求的子调用失败报 `demand-failed`。这时外层不能改选兜底子句。
3. [Widths](../source/Language/Layout/source/Widths.vt) 只在布局入口实际停在相应的预算检查后运行。它沿用求解器的固定位置、剩余位数和传播过程。已知冲突优先报告。还有新依据可传播时，先传播再判断是否缺少条件。`map` 可以在取得位置后成功，`mixed` 还要检查结果和实际写回，工具不会替 `map` 补跑 `mixed`。
4. [Origins](../source/Language/Origins/source/Origins.vt) 从已有的工程包恢复实例、片段和导入边。它会读取工程声明，不运行用户入口或重跑生成器。[位置索引](../tool/locations.py) 在分叉展开前的字节行中查找拼写，沿别名回溯到使用处。工程中的文件键只用作显示名。若同名调用无法唯一定位，`candidate` 只列出可能的位置。

`Main ~ => Fail 0` 和 `Main ~ => (65 : Fail 0)` 都可以在 `Serialize` 的第一条子句观察到 `Fail 0`。若只有 `Fail 1 => 0`，前者的根调用没有可用子句，报 `no-rule`。后者为了输出已构造的串而读取尾部，报 `demand-failed`，已验证的 65 也不会写出。运行器从 `Enter` 和 `OpenCall` 两帧下面的返回地址识别根观察。它直接返回 `Output`，尾部观察则先返回 `Share`。

`Main ~ => F 0` 配上 `F 0 => F 1` 时，`F 0` 能成功进入规则。失败现场仍能确定耗尽的规则名 F，但仅凭名字无法区分两个调用位置。此时工具指向 F 的声明，把外部调用和递归调用都标为候选。工程入口本身也有一次隐式调用，导出的规则还可能由其他实例通过别名调用。重复声明按实例和局部分组检查，写回冲突只对同一对花括号内的目标归组。

例如 `Pick Fail 0` 在 `Pick 1 => (65)` 处要求观察 `Fail 0`。若 `Fail` 只有 `Fail 1 => 0`，即使后面还有 `Pick _ => (66)`，也必须报告子计算失败。换成 `Pick 0` 则可以继续试配并返回 66。`Drop _ => (65)` 根本无需观察实参，传入无限递归的 `Loop ~` 仍能成功。

[诊断入口](../tool/diagnose.py) 缓存工具自身的地址表，校验构建记录、两个 ELF 和表内容。用户程序的符号表仅在本次失败时生成。辅助程序单次限时 120 秒，原程序仍按自身语义执行。未覆盖的失败、缺少构建记录或无法还原来源时，保留规则、地址或通用失败信息。运行器读到的寄存器和偏移取决于当前 [Runtime](../source/Language/Compiler/source/Machine/Runtime.vt)，修改调用约定时要同步复核。

## 从 V1.2 复核种子

先确认本地历史包含 [V1.2 的提交](https://github.com/anreonyr/Verto/commit/79306cb52cc588b15b604bf4771b9647d6b960a7)。在本版仓库根目录运行以下命令。V1.2 自身的来源见[输出规则](output.md#从-v11-复核种子)。

~~~sh
set -eu
make build/run build/supply
git show 79306cb52cc588b15b604bf4771b9647d6b960a7:tool/seed.elf > build/v12.elf
build/supply build/v12.elf source core build/v13.src > build/v13.elf
cmp build/v13.elf tool/seed.elf
make verify
cmp build/v13.src build/core.src
for goal in symbols origins widths; do
    sh tool/build.sh build/g3.elf "$goal" "build/replay-$goal" fresh
    cmp "build/$goal.src" "build/replay-$goal.src"
    cmp "build/$goal.elf" "build/replay-$goal.elf"
done
~~~

| 产物 | 字节 | SHA-256 |
|---|---:|---|
| V1.3 种子及三代编译器 | 1,270,560 | `d5e006c5b77519aa59d111321bd701027df21e29272db7321c8c5d71ecec91ef` |
| Core 输入 | 90,939 | `fcb6c34d0e24bbc3bb389d3b037bd071b90f5d6408f4098a6d97dc27ef83e143` |

[入口回归](../test/test_diagnostics.py) 同时检查退出状态、定位和原始载荷。[工程回归](../source/Language/Origins/test/test_origins.py) 覆盖按需补齐的工程记录、计算得到的声明、跨文件分叉和两次改名。三个辅助目标按需构建，常规 `all` 仍包含原有的 12 个目标。

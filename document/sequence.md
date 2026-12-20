# V2 · 消除 cat

V0 的 36 处 `cat` 已从当前自举源码移除。前端不再识别它，后端不再提供它，生成的运行时也没有双向量复制例程。V2 仍支持逻辑上的有序序列。**Term 的标签和字段需要可按顺序找到，物理上不必相邻。** 最直接的证据来自同一个 `Pair(17,29)` 的实际访存。

| 后端 | 标签 | 第一个字段 | 第二个字段 |
|---|---|---|---|
| 默认 | `0x4001998` | `0x40019a0` | `0x40019a8` |
| 分散放置 | `0x6001998` | `0x40019a0` | `0x60019a8` |

[探针](../tests/layout/probe.pat) 同时用普通字段操作和原始访存读值，检查选中位置与未选中位置。两版还都用自己的布局读写整台编译器的 Term 和 Continuation，分别完成三代自举。地址是访客进程中的地址，不代表物理内存芯片的位置。

## 1　从实际调用出发

[冻结的 V0 输入](../seed/v0.pat) 保留了被改写前的代码。[审计脚本](../tests/layout/sites.py) 从旧种子解析的 Image 中找 `Invoke(cat,2)`，跳过数据声明。[逐次清单](verification/cat.csv) 中声明从 1 编号，求值操作从 0 编号。下表覆盖 31 条声明内的 36 个调用点，其中前端 5 个，后端 31 个。

| V0 声明 | 调用者 | 次数 | 旧调用的用途和 V2 处理 |
|---:|---|---:|---|
| 53 | emit / Pack | 1 | 把 Join 放到结果末尾。先把 Join 压入后缀，再展开字段。 |
| 54 | emit / Call | 1 | 给 Named 或 Lambda 带上 args。用完整名字判定 fn，直接构造两种候选。 |
| 57 | application / Named | 1 | 把 Invoke 放到实参之后。将其作为实参展开的后缀。 |
| 58 | application / Lambda | 1 | 把 Parameters 标签接到实参前面。先检查两个参数，再分别读取变量和函数体。 |
| 61 | expressions / Cons | 1 | 连接首表达式和剩余指令。将右边生成的结果传给左边。 |
| 105 | analyze / Before | 1 | 将 change 标签放到 State 前面。旧 State 标签从未使用，直接用 change 替换它。 |
| 117 | snapshot / State | 4 | 合并 a、b、c 与栈前缀，三次普通 append 保持顺序，最后用 cons 加 Fields 标签。 |
| 149 | select / Pack | 1 | 给 Up 或 Down 带上 dst 和 shape，交给 place。 |
| 151 | place / Up | 1 | 给待构造形状带上 dst，交给 construct。 |
| 152 | place / Down | 1 | 给待保存的后继形状带上 dst，交给 saveRecord。 |
| 153 | construct / Named | 1 | 给 Spread 带上 tag 与 dst，保留参数顺序。 |
| 167 | select / Nested | 1 | 给 Fields 带上保存偏移，交给 spill。 |
| 175 | select / Reload | 1 | 给 Fields 带上恢复偏移，交给 reload。 |
| 243 | plan / Plan | 1 | 给当前编码操作带上剩余计划 Context。 |
| 245 | fixedPart / Part | 1 | 给 Context 带上常量值和宽度。 |
| 247 | planOp / Load | 1 | 给 Context 带上待查找的形参名。 |
| 248 | sourcePart / Context | 1 | 给 Cut 带上形参序号和更新后的 Context。 |
| 251 | cutPart / PlaceMask | 1 | 用 Place 保存四项与原 Context，登记 Run 后只把宽度传给 advance。 |
| 262 | scalarCase / Unary | 1 | 给重定位操作带上 PC。 |
| 283 | pack / PackWord | 1 | 给 Layout 带上实参视图和 PC。 |
| 294 | cuts / TakeCut | 1 | 给每条 Run 带上已解析的参数。 |
| 317 | install / Code | 1 | category 是零字段标签，直接把它放到 name、p、c 前。 |
| 339 | before / BeforeOp | 1 | 给操作带上绑定表与后继状态，交给 transfer。 |
| 347 | checked / State | 3 | 唯一观察是总长度是否为零。四个非负长度按位或为零当且仅当全部为零。 |
| 362 | front / Begin | 1 | 将匹配指令与求值指令合成反向分析的遍历顺序，使用普通 append。 |
| 367 | matchSteps / Step | 1 | 给待匹配指令带上当前 Ctx。 |
| 369 | matching / Save | 1 | 给内部指令带上 Ctx 和绑定名。 |
| 382 | readStep / Inline | 1 | 给词法操作带上失败目标。 |
| 392 | results / WithSlot | 1 | 给求值操作带上 Eval。 |
| 428 | expression / Step | 1 | 给后端操作带上剩余 Work。 |
| 431 | operation / Invoke | 1 | 给 Work 带上名称与实参数量。 |

对应源码在 [输出生成](../source/output.pat)、[活跃性分析](../source/live.pat)、[前端特化](../source/facts.pat)、[指令选择](../target/riscv64/select.pat)、[编码](../target/riscv64/encode.pat) 和 [一般调用](../target/riscv64/native.pat)。

## 2　把上下文与序列连接分开

考虑旧的 `operation` 分派。输入操作为 `Invoke(name,n)`，另有后续工作 w。只需让接收规则同时得到这三项。旧实现生成 `Invoke(name,n,w)`，新实现生成 `Invoke(w,name,n)`，并同时调整接收方的绑定顺序。标签和原字段之间可插入一个或两个字段。

```text
attach = With(t,a) => cons(head(t),cons(a,rest(t))) .
attach = With(t,a,b) => cons(head(t),cons(a,cons(b,rest(t)))) .
```

对合法 Term，设它的逻辑视图为 [标签, x₁, …, xₙ]。去首后得到原字段，先放上下文再恢复标签，结果为 [标签, a, x₁, …, xₙ]。所有原字段恰好出现一次。这里依赖按序访问和标签位于逻辑首项的约定。字段数仍由候选匹配检查。调用者没有计算任何 Cell 地址。

真正需要连接两段序列时，只剩以下普通规则。

```text
append = Onto(xs,ys) => append(attach(With(split(xs),ys))) .
append = Nil(ys) => ys .
append = Cons(ys,x,xs) => cons(x,append(Onto(xs,ys))) .
```

`split` 返回 `Nil()` 或 `Cons(x,xs)`。一元规则不能直接传第二个参数，`attach` 把右序列作为一个完整字段带到下一次匹配。它只用 head、rest 和固定次数的 cons，因此推导没有环。

- 左长为 0 时，结果为 ys，元素顺序完全一致。
- 左长为 n+1 时，先取 x，再在长度 n 的左尾上递归。按归纳假设得到原尾接 ys，在头部放回 x 即得所需结果。每步左长严格减一。
- 可观察的等价范围是元素与次序。空左序列直接返回 ys，旧实现可能分配一个新 Site。对任意能看原始描述符、分配失败或别名的程序，两者不保证等价。

默认后端的 cons 要复制尾部。因此左长 n、右长 m 时，只算这 n 次结果构造，就要复制 nm+n(n−1)/2 个尾元素。V2 把这类调用限制在短的活跃槽序列及前端控制流分析。表达式生成采用下面的另一种推导。

## 3　直接生成正确次序

[输入规则](../source/compiler.pat) 生成 `Program`，保留每一条右侧表达式树。[通用 Term 规则](../source/output.pat) 在 [build](../source/build.pat) 入口把它变成原先的 `Image`。这样可以使用一般规则的求值栈，原来的三槽前端无需加入新操作。

令 E(e,s) 表示生成表达式 e 的指令，并将 s 作为后缀。变量在 s 前放一个 Load。调用先把 Invoke 放到 s 前，再从最后一个实参向前构造。以两个实参为例，生成结果为 E(a,E(b,Invoke(f,2) · s))。对表达式树归纳，恰等于原来的后序遍历再接 s。这里改变的是构造指令序列的次序。生成的指令仍按 a、b、调用的顺序求值。Pack 的终结操作是 Join，Slice 仍依次生成 Load、Cut。fn 的函数体单独以空后缀开始。

[Image 对照程序](../tests/layout/image.pat) 仅替换最终消费者，按层写出种类、长度或整数、文本字节和每个字段。V0、默认 V2 与分散布局 V2 在四份相同输入上逐字节比较，包括三份完整自举源码及 [边界样例](../tests/layout/sample.pat)。这项检查会捕获三代稳定重现的错误字段顺序。它有意忽略 Site，不把 fn 生成 Close 的测试扩大为完整闭包执行支持。

## 4　消除隐含调用

只删 36 个显式调用仍有三个问题。

1. [facts.pat](../source/facts.pat) 的前端 builtin 和 [ops.pat](../target/riscv64/ops.pat) 的后端 intrinsic 都要删除对应分派。测试分别向两个位置重新注入原调用，均应以状态 3 退出且不产生输出。
2. 旧的两条 cons 路径都先用 Single 分配单元素向量，再调用 Cat。现在 [Prepend](../target/riscv64/value.pat) 只接收一个值和一个尾序列，先检查容量，再一次性预留长度加一的目标，写首项并复制尾项。单元素中间分配和双输入复制过程均已删除。
3. 解析器的 Collect 从临时区收取重复匹配的结果。它直接读一段线性临时区，写入逻辑 Cell。它不能借用按 Cell 布局读取尾部的循环，因为临时区有独立的地址解释。两条循环都有独立的零长度退出路径。

## 5　逻辑顺序与存储放置

[默认实现](../target/riscv64/cells.pat) 将 CellRead、CellWrite 直接选成 LD、SD。[另一套实现](../tests/layout/banked.pat) 在访存前将逻辑字节位置 q 映射为

```text
physical(q) = q XOR (((q >> 3) AND 1) << 25)
```

地址按 8 字节对齐。每个 64 MiB 块内，偶数 Cell 留在原位，奇数 Cell 交换两个 32 MiB 半区。映射不改变第 3 位，因此再做一次得到原地址。它是双射，没有别名冲突。分配区按 64 MiB 对齐，大小为其整数倍。所有偏移先加到逻辑地址上，再执行这个映射。若只映射首地址再加字段偏移，就会读错第二项。

普通 Term、匹配取项、保存与恢复后继、向量复制都走同一对访问规则。输入文本、输出字节、后端表达式栈、常量池和解析临时区保持各自的寻址规则。分散布局使用 G、H 两个临时寄存器，重复匹配跨恢复保存的位置改由 F 持有。

[MakeNode](../target/riscv64/native.pat)、[上下两端的记录分配](../target/riscv64/select.pat) 和 [序列构造](../target/riscv64/value.pat) 负责检查容量并安排存储。普通的 append、attach 和 emit 不直接分配字节。两个实现仍共用计数、起点、逻辑索引及原始描述符约定。这次反例排除了物理邻接的必要性。任意链表、惰性树或完全不透明的 Term 是否能直接替换现有逻辑视图，仍需单独推导。

## 6　九条能否继续缩到八条

[V1](intrinsics.md) 的九条实验还依赖 cat，因为它用单元素视图和 cat 推导 cons。直接重放这项替换会重新引入已删除的依赖。

[八条实验](../tests/layout/compact.py) 用 [独立的向量分配规则](../tests/layout/slab.pat) 替换旧推导。线性目标为这个实验留下最后 8×2²⁰ 个 Cell，前 184×2²⁰ 个供常规分配。保留的槽 8 记录向量区已用长度，分配前检查新长度，随后用 put 写首元素并逐项复制尾部。该分配器随编译进程结束而释放。它只适用于这个线性布局。pick 的两部分掩码互斥，可以直接用加法合并。

QEMU 的三个完整 ELF 相同，仓库执行器再用第三代重建同一文件。此时后端仅保留 `add sub shl shr band lt load put`。这个结果只限定后端 intrinsic 表。前端还有 `nil cons size split number` 的独立分派，运行时还承担构造、控制流和输入输出。八条是否最少尚未证明。

## 7　验证与代价

| 自举版本 | 后端 intrinsic | 完整 ELF 字节 | 自编译动态指令 | 退出时 Free |
|---|---:|---:|---:|---:|
| V0 | 27 | 535,207 | 629,493,527 | 23,054,170 |
| V2 默认 | 26 | 535,238 | 647,682,763 | 25,031,167 |
| V2 分散布局 | 26 | 535,252 | 1,017,123,769 | 29,193,001 |
| V2 线性缩减实验 | 8 | 535,416 | 5,467,820,508 | 175,714,417 |

Free 只记录退出时常规分配区的游标，未计入后继栈的峰值或独立向量区。动态指令来自仓库执行器，不能换算为真机耗时。前两种 V2 布局都保留 2²⁵ 个 Cell 的容量。八条实验需要更大的工作区，所以默认版本保留常用指令选择。

首次用 [V0 种子](../seed/verto.elf) 编译 V2，会得到一份过渡编译器。它具备新生成规则，但自身的指令由旧规则生成。过渡编译器再编译 V2 才得到 B1。分别用 B1、B2 继续编译得到 B2、B3。三代的指令区与完整 ELF 各自相等。仓库执行器和 QEMU 还逐代比较默认版，B3 再独立生成自身。切换布局也有同样的一代延迟。用另一种布局的编译器起步，经过过渡产物后均可恢复目标布局的相同 ELF。

使用小端 Linux、C11 工具链、GNU Make、coreutils、Python 3 和 qemu-riscv64。LLVM 检查需要 libLLVM-19。缩减实验的访客可写段为 1,599 MiB，建议单独运行。

```sh
make clean
make v2
make test
make llvm
make compact
```

[两种布局与交叉验证](verification/v2.log) · [修改生成规则、恢复、错误输入和 LLVM 对照](verification/v2-test.log) · [八条实验](verification/compact.log) · [验证程序](../tests/layout/verify.py)

旧种子、[旧源码](../seed/v0.pat) 和旧测试仍保留 cat，支持 `make v0` 和 `make v1` 重放历史实验。验证当前 V2 固定点只需 V2 ELF 和当前源码。尚未在 RISC-V 真机上复核。

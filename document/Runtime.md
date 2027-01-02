# 从一次共享读取看流式运行时

[Sharing.vt](../test/runtime/Sharing.vt) 让两个位置引用同一个 `Later input`。第一次匹配取出 `L`、`R`，随后重建输入列表，最后再检查一次原来的结果。输入足够长时，两次观察之间会经过一次回收。如何确认第二次仍然读到了同一次替换的结果？

## 在原生进程中验证

在仓库根目录执行 `python -Bu test/verify.py heap`。[堆测试](../test/heap.py) 在同一宿主上编译两份程序。普通程序和带[观察规则](../test/runtime/Observe.vt)的程序都必须输出 `LRLR`。测试版本在进程退出时另将一组固定长度的计数与槽内容写入标准错误。观察规则只在[临时工程](../test/runtime/variant.py)里绑定，不进入发布的编译器或用户镜像。

在 Linux 上输入 65,536 字节，第一次发布完成时已经发生两轮回收。再次观察同一个槽时已经发生三轮回收。两个子节点的位置在两次观察中分别为 50351104 和 50352672。测试还要求跟踪的槽在初次领取后没有再次分配，避免把复用同一个地址误判为共享。

另一项测试把堆限制为初始 2 槽、最多 32 槽。保留 32 个输入字节时可以原样返回，第 33 个字节要求新的活槽时应失败且不输出前缀。允许中间结果消失的 `Walk` 则可以复用已释放的槽。

## 待求值的替换如何完成

[Node.vt](../Compiler/Runtime/Node.vt) 的 `MakeSuspension` 先领取槽，写入参数和延期执行的入口，最后写 `DelayTag`。读者通过 [Delay.vt](../Compiler/Runtime/Delay.vt) 的 `InspectValue` 检查当前标签。

1. 已有结果时直接返回。遇到 `DelayTag` 时，`OpenDelay` 先保存读者，再用捕获的参数进入规则。
2. [Continuation.vt](../Compiler/Runtime/Continuation.vt) 用五个字保存读者的输入、局部值、局部基址、返回位置和等待结果的槽。普通调用只需要保存返回位置，尾调用沿用原来的返回位置。
3. 若直接返回一对节点，`PublishPair` 可以把两个子节点写到等待的槽。若返回现成的结果，`ShareValue` 按结果标签复制有效字段。空树会清掉两个捕获字，原子只保留身份。每条路径都在有效字段就绪后写入结果标签。
4. `RestoreReader` 恢复之前的读者。后续引用同一节点时，`InspectValue` 看到的是结果标签。

未使用的替换不用执行。[Unobserved.vt](../test/runtime/Unobserved.vt) 在同一个 Cell 的内容里放入会失败的应用。输入 `D` 丢弃该 Cell，返回 `Y`。`S` 只取位置，返回 `S`。`W` 改写内容再取新值，返回 `N`。只有 `F` 要求旧内容，因而失败。

## 哪些比较能跳过

[Equality.vt](../Compiler/Runtime/Equality.vt) 先逐项比较头部均为原子的列表前缀。对于相同地址的静态位串，已知其内部没有延迟节点，可以直接进入下一项。遇到延迟节点或嵌套头部，改为按树比较，同一位置先观察左侧，再观察右侧。前面已经不同就不再要求后续内容。

一个尚有未完成替换的节点，即使被两边共同引用，仍可能在完成过程中失败。`SameNode` 对未取得证明的节点继续检查子树。`ConfirmPair` 只在两侧子树都比较完成后记录共同的证明编号。编号耗尽时停止增加这种快捷判断。[Traversal.vt](../Compiler/Runtime/Traversal.vt) 负责完整遍历，只有两个子节点都完成的 Pair 才会取得完成标记。

## 空闲槽与回收

两个 x64 目标都使用[相同的偏移约定](../Compiler/Target/ABI/X64/Homes.vt)。显式栈从 `0x02002000` 起，堆从 `0x04000000` 起，默认先开放 1 MiB。[Quota.vt](../Compiler/Target/System/Quota.vt) 给出容量上下限。[Linux](../Compiler/Target/System/Linux/Memory.vt) 扩展映射时允许移动基址，[Windows](../Compiler/Target/System/Windows/Memory.vt) 预留空间后逐段提交。

每个堆槽 32 字节。[Node.vt](../Compiler/Target/Layout/Node.vt) 和 [Payload.vt](../Compiler/Target/Layout/Payload.vt) 给出了字段的物理偏移。

| 偏移 | 持有对象时 | 空闲或回收时 |
|---:|---|---|
| 0 | 标签，Pair 还可在高位保存证明 | 空闲链后继 NextFree |
| 8 | 首项、原子身份或捕获参数 | 无需追踪 |
| 16 | 尾部或延迟入口 | 无需追踪 |
| 24 | 独立的 MarkLink | 回收时组成待访问链 |

[Heap.vt](../Compiler/Runtime/Heap.vt) 优先从空闲链领取，链空时尝试推进前沿。两者都不可用才进入 [Collection.vt](../Compiler/Runtime/Collection.vt)。

- 从当前参数、局部值、当前值、构造中的首项和显式栈取得根。只让堆区间中的未标记节点进入待访问链。非零的 Nil 地址作为链尾标志。
- Pair 追踪两个子节点。Delay 只追踪捕获参数，入口属于代码。原子与空树没有子节点。
- 标记完成后逐槽扫描，存活节点清除标记，其余节点归还空闲链。回收过程中无需再申请工作节点。
- 归还空间不足当前开放容量的四分之一时请求扩容。目标把容量翻倍并按上限截断。扩容失败后仍可尝试领取已归还的槽。重试时若两种来源都已耗尽，直接退出失败。

### 取出链头时，哪一步必须在前

[FreeList.vt](../Compiler/Runtime/FreeList.vt) 的 `TakeFirst` 同时要求两件事。领取结果要等于旧链头，新链头要等于旧链头指向的后继。这里旧链头既是一个待交付的值，也是读取后继时的基址。

[Dependency.vt](../Compiler/Compilation/Dependency.vt) 的 `StillNeeded` 检查另一项的内容和目标地址。`OrderChanges` 因而先保留旧头，再用它读取后继。归还一个已脱离的槽时，先把旧头写入归还槽的 `NextFree`，随后把归还槽设为新头。可以用[独立的空闲链示例](../test/runtime/FreeList.vt)观察对应的值。输入 `AB` 得 `AAB`，分别为领取结果、原来的头和新的头。空输入得 `E`，无需读取后继。

## 从逻辑关系到目标指令

[Process.vt](../Compiler/Runtime/Process.vt) 的 `Process` 接收启动位置、最外层返回位置和传输步骤，组合调用、共享、构造、分配、回收和比较。[Build.vt](../Compiler/Target/ISA/X64/Stream/Build.vt) 把它们与进程启动、调用入口和用户程序共同装入流式镜像。编译器自身也走这条路径。

| 需要改变的内容 | 查阅位置 |
|---|---|
| 步骤展开、联合更新顺序 | [Compilation/Dependency.vt](../Compiler/Compilation/Dependency.vt) |
| 逻辑角色的存放位置、寄存器号 | [ABI/Lifetimes.vt](../Compiler/Target/ABI/Lifetimes.vt)、[ABI/X64/Homes.vt](../Compiler/Target/ABI/X64/Homes.vt) |
| 读写字段、调用、跳转、保存帧 | [ISA/X64/Stream/Control.vt](../Compiler/Target/ISA/X64/Stream/Control.vt) |
| 输入输出、开放堆区间、退出 | [Linux](../Compiler/Target/System/Linux)、[Windows](../Compiler/Target/System/Windows) |

[Stream.vt](../Process/Binding/Stream.vt) 为默认字节流入口读取完整输入，然后启动用户规则。返回时先验证整个输出串，最后才发送字节。因此末尾的求值错误不会留下成功前缀。设备写入一旦部分完成，已经交付的字节无法撤回。发送游标只按实际完成数推进，写入零字节或完成数超过请求量都导致失败。

服务缓冲区的每个暂存字只使用低八位。输入先定位到 [StartOctets](../Compiler/Runtime/Process.vt) 构造的列表。偏移 `0x03000000` 起的 64 KiB 容纳 256 条串，每串八个普通 Pair，最后一项的尾部指向空树。下一页的头两个槽存放两个位原子，普通名称从再下一页分配。这个布局允许直接引用闭合字面量。动态构造的值与常量共享同一套结构比较，输出也按首项、尾部的顺序检查八次，确认最后为空后再编码。

两个 x64 服务最多传输 128 字节。[Linux](../Compiler/Target/System/Linux/Stream.vt) 通过系统调用读写，[Windows](../Compiler/Target/System/Windows/Stream.vt) 使用同步文件接口。另一种[状态程序](Platform.md)直接进入用户计算，使用固定大小的状态包，无需字节流运行时。

## 服务名称如何得到入口

[Services](../Process/Binding/Calls.vt) 按驱动的参数顺序给出九条规则。[Wrap](../Process/Binding/Connect.vt) 从这些规则的左侧提取名称，把它们和工程入口一起传给驱动。规则本身和用户定义一起交给 [GroupRows](../Compiler/Compilation/Loop.vt)。同名分支依次匹配，只有可达的规则才会得到地址。直接调用和作为参数传递的名称都使用这份地址。运行时内部的 `Receive`、`ValidateOutput` 等标签只供指令跳转。

例如，给读取服务加一条优先匹配空树的规则，令它返回 `['!']`。输入为 `Z` 时，`input ~` 返回 `!`，随后 `input [~]` 仍能读到 `Z`。若把名称直接指向设备读取循环，第一次调用就会消耗输入。

### 调用位置如何确定

1. [Destination](../Compiler/Compilation/Construction.vt) 把有定义的常量头解析成 `At name`。已知位置和这些名称都生成 `Delay [key, Bare input]`。无定义的常量仍构造数据，动态调用仍从参数取头。
2. [References](../Compiler/Compilation/Reachability.vt) 追踪操作数里的名称。例如，若一条规则只在延期写入的参数中被引用，它仍须生成。规则组合和循环退出都将代入后的值交给该位置。
3. [x64](../Compiler/Target/ISA/X64/Stream/Build.vt) 和 [RV64I](../Compiler/Target/Image/Stream.vt) 分别给运行时位置和规则位置共同布局。启动时的 `Go entry` 也查询这份表。RV64I 放宽跳转后保留前缀每个字的位置，包含一个指令包的第二个字。
4. [进程绑定](../Process/Binding/Project.vt) 提供数据传输和服务实现。普通工程可以替换这份绑定。读写节点字段、保存根、处理短写和调用宿主仍需具体的机器实现。被引用的服务名称与实现位置分别决定规则的可达性和跳转目标。删除未引用的规则不保证删除其共享的机器实现。

运行 `python -Bu test/verify.py definitions` 可检查[混合分支、组合、嵌套的延期调用、循环出口及未引用定义](../test/definitions.py)。

## 一次服务调用期间保留什么

[入口绑定](../Process/Binding/Connect.vt)复用普通规则的调用、返回和共享。默认过滤器直接从 `Refill` 进入，返回后验证输出。具名规则从 `Begin` 进入，返回到 `Finish`，不会自动展开返回的树。服务调用经 `ReturnValue` 交付结果，保存的参数与其他调用一样由 [CollectRoots](../Compiler/Runtime/Collection.vt) 跟踪。x64 的[进程内调用入口](../Compiler/Target/ISA/X64/Stream/Exchange.vt)只负责建立独立的堆、栈帧和内存端口。

以[构建驱动](../Compiler/Driver/Build.vt)请求读文件为例，[适配规则](../Process/Adapter.vt)决定哪一次匹配必须先完成。

1. `Offer` 只匹配操作与参数，未完成的替换作为 `saved` 传递。
2. `read path` 先观察整个路径。验证期间可能进入其他调用，调用帧保留外层参数。只有全部验证完成后才占用请求区并复制字节。
3. `Reply` 先区分回复是否为空。即便后续规则完全忽略文件内容，读取也已发生。此时才把 `saved` 和回复交给 `Drive`。
4. 结束请求直接丢弃尾部。失败请求先完成消息输出，再调用失败服务。

[独立入口测试](../test/ports.py)还检查两次不同的写入、同一次写入的共享、输出尾部求值失败与嵌套写入。若外层准备写出 `AC`，而观察尾部时必须先写出 `B`，结果为 `BAC`。已经完成的独立写入会保留。

`publish [path, bytes]` 依次观察路径和内容。`run [image, input]` 沿用构建时先观察输入、再观察镜像的顺序。两次观察都成功后，绑定才向宿主传递数据及字段边界。嵌套服务可以在验证期间完成，外层调用失败不会撤销已完成的写入。传输上限与适用平台见[服务边界](Targets.md#服务边界)。

## 入口变更的成本

在 Linux x64 上用同一段程序反转 `bytes(range(256)) * 256`。默认入口只使用下面的 `Main` 和 `Turn`，具名入口再加入 `Platform` 和 `Copy`。两条路径在原生执行和模拟执行时都逐字节返回逆序输入。

```verto
Main xs => Turn [xs, ~]
Turn
    [~, tail] => tail
    [[x : xs], tail] => Turn [xs, [x : tail]]

Platform ~ => Copy
Copy [main, get, put : _] => put main get ~
```

| 入口和版本 | 镜像 B | x64 指令 | 栈峰值 B | 领取槽数 | 堆前沿峰值 B | 回收次数 |
|---|---:|---:|---:|---:|---:|---:|
| 默认，826baab | 6,824 | 35,597,599 | 16 | 131,074 | 4,194,368 | 3 |
| 默认，e552fa7 | 6,824 | 35,597,599 | 16 | 131,074 | 4,194,368 | 3 |
| 默认，统一位置后 | 6,814 | 35,597,596 | 16 | 131,074 | 4,194,368 | 3 |
| 具名，826baab | 9,084 | 35,598,792 | 88 | 131,085 | 4,194,400 | 3 |
| 具名，e552fa7 | 9,139 | 35,598,794 | 88 | 131,085 | 4,194,400 | 3 |
| 具名，统一位置后 | 9,965 | 35,598,894 | 96 | 131,085 | 4,194,400 | 3 |

在未插桩的 ELF 上用 Unicorn 2.1.4 逐条计数，记录 R12 最大值减去栈起点 `0x02002000`。从进程入口计到退出系统调用，读写每次完成可用的请求量，不计内核指令和宿主栈。另用[观察版本](../test/runtime/variant.py)在原生系统测量内存，领取数为前沿分配加空闲槽复用，堆前沿峰值为前沿分配数乘以 32。该值包含已经释放的槽。

再用各版的 `observed-compiler` 处理本版 `LinuxX64` 的最后一个完整工程请求。三次输出均与相应种子逐字节一致。这里只计单次编译，未包含依赖发现和多代比较。

| 版本 | 输入 B | 种子 B | 领取槽数 | 堆前沿峰值 MiB | 回收次数 |
|---|---:|---:|---:|---:|---:|
| 826baab | 297,968 | 1,046,977 | 38,815,430 | 64 | 42 |
| e552fa7 | 298,670 | 1,050,236 | 38,932,599 | 64 | 43 |
| 统一位置后 | 299,367 | 1,048,625 | 39,935,501 | 64 | 43 |

具名入口包含参数验证和宿主调用代码。即使只使用标准流，这部分也会增加镜像大小。自编译时各版输入不同，领取数的变化包含源码变化的影响。

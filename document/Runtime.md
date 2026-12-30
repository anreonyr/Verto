# 从一次共享读取看流式运行时

[Sharing.vt](../test/runtime/Sharing.vt) 让两个位置引用同一个 `Later input`。第一次匹配取出 `L`、`R`，随后重建输入列表，最后再检查一次原来的结果。输入足够长时，两次观察之间会经过一次回收。如何确认第二次仍然读到了同一次替换的结果？

## 在实际生成的 ELF 上验证

先在仓库根目录构建好编译器，再执行以下命令。程序输出 `LRLR`，统计信息写到标准错误。逐次事件写入 CSV，汇总数据写入 JSON。

```sh
make build/observe
build/run build/Verto.elf < test/runtime/Sharing.vt > build/sharing.elf
python3 -c 'import sys; sys.stdout.buffer.write(bytes(range(256))*256)' |
    VERTO_AUDIT=build/sharing.csv VERTO_REPORT=build/sharing.json \
    build/observe build/sharing.elf
printf '\n'
awk -F, '$2=="force" || $2=="published" || $2=="reobserve" {print $2, $4, $5, $7, $8}' build/sharing.csv
```

`awk` 依次打印事件、槽的领取序号、回收轮次和两个载荷字。下表是一组实测结果。具体地址和计数可能随代码布局而变。检查同一领取序号的事件时，先看该槽的用途。

| 事件 | 领取序号 | 回收轮次 | 第一个字 | 第二个字 |
|---|---:|---:|---:|---:|
| force | 65,537 | 2 | 268435456 | 69096 |
| published | 65,537 | 2 | 50351104 | 50352672 |
| force | 65,543 | 2 | 270532768 | 68912 |
| published | 65,543 | 3 | 50396928 | 272629952 |
| reobserve | 65,537 | 3 | 50351104 | 50352672 |

第一行的两个字是待执行规则捕获的参数和入口。第二行的同一槽已经保存结果的两个子节点。第二次 `force` 发生在另一个槽上。到最后一行，第一份结果经历了回收，两个子节点地址仍然相同。按领取序号跟踪可以区分同一地址的多次复用。

观察器通过 [Directory.vt](../Compiler/Target/Image/Directory.vt) 写入镜像的只读目录取得事件地址及寄存器分配。`VERTO_REPORT` 中的 `allocated` 是累计领取字节数，包含回收后再利用的槽。`peak` 是同时占用过的最大槽空间，`heap` 是分配前沿相对堆起点的距离，`stack` 为显式栈峰值。比较各次执行时应使用同一输入。

运行 `make heap` 会[自动核对](../test/heap.py)两次观察的领取序号、槽地址和两个子节点地址，并要求两次观察之间确实发生了回收。同一测试还在临时工程中将堆限制为初始 2 槽、最多 32 槽。保留 32 个输入字节时可以原样返回，第 33 个字节要求新的活槽时应失败且不输出前缀。允许中间结果消失的 `Walk` 则可以复用已释放的槽。

## 待求值的替换如何完成

[Node.vt](../Compiler/Runtime/Node.vt) 的 `MakeSuspension` 先领取槽，写入参数和延期执行的入口，最后写 `DelayTag`。读者通过 [Delay.vt](../Compiler/Runtime/Delay.vt) 的 `InspectValue` 检查当前标签。

1. 已有结果时直接返回。遇到 `DelayTag` 时，`OpenDelay` 先保存读者，再用捕获的参数进入规则。
2. [Continuation.vt](../Compiler/Runtime/Continuation.vt) 用五个字保存读者的输入、局部值、局部基址、返回位置和等待结果的槽。普通调用只需要保存返回位置，尾调用沿用原来的返回位置。
3. 若直接返回一对节点，`PublishPair` 可以把两个子节点写到等待的槽。若返回现成的结果，`ShareValue` 按结果标签复制有效字段。空树会清掉两个捕获字，原子只保留身份。每条路径都在有效字段就绪后写入结果标签。
4. `RestoreReader` 恢复之前的读者。后续引用同一节点时，`InspectValue` 看到的是结果标签。

未使用的替换不用执行。[Unobserved.vt](../test/runtime/Unobserved.vt) 在同一个 Cell 的内容里放入会失败的应用。输入 `D` 丢弃该 Cell，返回 `Y`。`S` 只取位置，返回 `S`。`W` 改写内容再取新值，返回 `N`。只有 `F` 要求旧内容，因而失败。

## 哪些比较能跳过

[Equality.vt](../Compiler/Runtime/Equality.vt) 先逐项比较头部均为原子的列表前缀。遇到延迟节点或嵌套头部，改为按树比较，同一位置先观察左侧，再观察右侧。前面已经不同就不再要求后续内容。

一个尚有未完成替换的节点，即使被两边共同引用，仍可能在完成过程中失败。`SameNode` 对未取得证明的节点继续检查子树。`ConfirmPair` 只在两侧子树都比较完成后记录共同的证明编号。编号耗尽时停止增加这种快捷判断。[Traversal.vt](../Compiler/Runtime/Traversal.vt) 负责完整遍历，只有两个子节点都完成的 Pair 才会取得完成标记。

## 空闲槽与回收

流式目标的堆从 `0x10000000` 起。默认先开放 1 MiB，保留区间上界为 `0x200000000`，实际可用容量还受执行器限制。显式栈从 `0x02000100` 起，独立于进程栈 x2。详见 [ELF.vt](../Compiler/Target/Image/ELF.vt)、[Quota.vt](../Compiler/Target/System/Quota.vt) 和 [Memory.vt](../Compiler/Target/System/Memory.vt)。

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

[Process.vt](../Compiler/Runtime/Process.vt) 的 `RunStream` 组合读写、调用、共享、构造、分配、回收和比较等步骤。[Build.vt](../Compiler/Target/ISA/RV64I/Build.vt) 把它们与进程启动、调用入口和用户程序共同装入流式镜像。编译器自身也走这条路径。

| 需要改变的内容 | 查阅位置 |
|---|---|
| 步骤展开、联合更新顺序 | [Compilation/Dependency.vt](../Compiler/Compilation/Dependency.vt) |
| 逻辑角色的存放位置、寄存器号 | [ABI/Lifetimes.vt](../Compiler/Target/ABI/Lifetimes.vt)、[ABI/Registers.vt](../Compiler/Target/ABI/Registers.vt) |
| 读写字段、调用、跳转、保存帧 | [ISA/RV64I/Runtime.vt](../Compiler/Target/ISA/RV64I/Runtime.vt) |
| 输入输出、开放堆区间、退出 | [System/Process.vt](../Compiler/Target/System/Process.vt) |

[Stream.vt](../Compiler/Runtime/Stream.vt) 读取输入直到文件末尾，然后启动用户规则。返回时先验证整个输出串，最后才发送字节。因此末尾的求值错误不会留下成功前缀。设备写入一旦部分完成，已经交付的字节无法撤回。发送游标只按实际完成数推进，写入零字节或完成数超过请求量都导致失败。

[ByteService.vt](../Compiler/Target/System/ByteService.vt) 的 Linux 实现每次读写一个字节，使用系统调用 63 和 64，发生 EINTR 时重试。进程退出使用 93。另一种[状态程序](Platform.md)直接进入用户计算，只借用共同的机器编码和镜像排布，无需字节流运行时。

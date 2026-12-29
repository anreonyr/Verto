# Linux x86-64 后端

## 从规则到指令

[模块清单](../src/Modules) 按顺序装配 95 个 v2 模块。前端、Core、机器计划、资源布局和全部 11 个 [Runtime 模块](../../compiler-r6/src/Runtime/)来自 r6。两个 x86-64 系统共享 [16 个模块](../../compiler-x64/README.md)，其中包括物理寄存器分配、指令编码、标签定位、控制转移、状态读写和冲突检查。以下 8 个模块由 Linux 目标提供。

| 概念 | 代码 |
|---|---|
| 字节流程序的入口、运行时顺序和用户代码位置 | [Stream/Build.vt](../src/Target/Stream/Build.vt) |
| 状态程序的入口、正常返回和错误分支 | [State/Build.vt](../src/Target/State/Build.vt) |
| x86-64 的 `syscall` 指令编码 | [ISA/X64/Syscall.vt](../src/Target/ISA/X64/Syscall.vt) |
| ELF 文件头、段、节、入口和标记 | [Image/ELF.vt](../src/Target/Image/ELF.vt) |
| 初始栈帧、系统调用号、信号、读写与退出 | [Linux/Process.vt](../src/Target/System/Linux/Process.vt) |
| 匿名映射、扩容和发布新上界 | [Linux/Memory.vt](../src/Target/System/Linux/Memory.vt) |
| 字节与运行时值之间的转换 | [Linux/Stream.vt](../src/Target/System/Linux/Stream.vt) |
| 逻辑寄存器和内存窗口的传输 | [Linux/State.vt](../src/Target/System/Linux/State.vt) |

例如，运行时发出 `GrowRegion` 请求。[生命周期映射](../../compiler-r6/src/Target/ABI/Lifetimes.vt)将 `CurrentLimit` 分配给 `Limit`，[NativeHome](../../compiler-x64/src/Target/ABI/Homes.vt) 为它指定相对于 RBP 的存储位置。Linux 的 `ResizeMapping` 通过 `SpillAddress CurrentLimit` 读取旧上界。更改寄存器分配和更改 Linux 扩容方式可分别在相应模块完成。

## 加载和地址

ELF64 使用小端、`EM_X86_64` 和 `ET_DYN`。入口是偏移 `0x2d0`，后面紧接实际的 `.text`，长度须小于 16 MiB。唯一的 `PT_LOAD` 覆盖文件头和代码，权限为读和执行。栈通过 `PT_GNU_STACK` 声明为读写。只读 `PT_DYNAMIC` 包含 `DF_1_PIE` 和空字符串表信息。没有解释器、共享库依赖或装载时重定位。

内核选择基址。字节流入口以 RIP 相对寻址获得代码起点 R14，R15 将数据偏移转换成进程内地址。硬件栈上保留 320 字节，依次用于系统服务的 64 字节临时区、128 字节分派表和 128 字节私有位置。语言调用使用显式延续、语言栈和跳转。

| 逻辑偏移 | 用途 |
|---|---|
| `0x02000000` | 映射起点。字暂存区和字节缓冲区位于开头 |
| `0x02002000` | 语言栈向上增长，检查上界 `0x02fff000` |
| `0x03000000` | 原子区 |
| `0x04000000` | 第一个堆节点。每个节点 32 字节 |

`mmap` 初始申请 32 MiB 固定区和 1 MiB 堆，权限为读写。增长时堆容量翻倍，至多达到共享[配额](../../compiler-r6/src/Target/System/Quota.vt)的 7.75 GiB。当前映射长度为逻辑上界减去映射起点。Linux 可以用 `mremap(MREMAP_MAYMOVE)` 整体移动映射。Cell 中的数据引用保持为逻辑偏移，分派表指向独立的代码段，因此只需更新 R15 和容量信息。扩容失败时不发布新值。

## 系统服务

系统调用号和返回值使用 RAX，参数依次使用 RDI、RSI、RDX、R10、R8、R9。内核改写 RCX 和 R11。服务入口保存跨调用仍然活跃的值。仅使用 `read`、`write`、`mmap`、`mremap`、`rt_sigprocmask` 和 `exit`。

单线程程序启动时屏蔽 SIGPIPE，使读端关闭时的 EPIPE 走普通失败路径。标准输入和输出使用阻塞文件或管道。读写遇到 EINTR 会重试。每次确认的字节数必须在请求内，零字节读取表示 EOF，零字节写入视为失败。字节流每次最多传输 128 字节，短写后由共享运行时继续发送未确认的后缀。编译失败或求值失败返回 1 且无输出。如果系统在外部写入过程中报错，已经送达的前缀无法撤回。

## 状态程序

状态程序只需硬件栈上的 4,368 字节空间，直接执行选出的 x64 指令。输入恰好是一个包，随后必须到达 EOF。前 256 字节是 x0 到 x31 的 32 个小端 64 位字，后 4,096 字节是逻辑地址从 `0x02000000` 开始的内存窗口。x0 必须为 0，x8 必须为 `0x02000800`。

成功退出码为 0，动态写冲突为 2，动态地址越界或未对齐为 3，运行时选中的错误分支为 10 加诊断编号。以上情形均返回 4,352 字节，x10 记录退出码，x17 按共享协议记录 93，x28 至 x31 记录结果探针和相应绑定。实际进程退出使用 Linux x86-64 的系统调用 60。输入长度、固定寄存器或系统服务错误返回 1。可用 [state.py](../tools/state.py) 在 JSON 与状态包之间转换。

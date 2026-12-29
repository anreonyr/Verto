# Windows x64 后端的边界

## 一份源码决定一个目标

可执行文件的格式由**生成这份文件的编译器**决定。编译器以后生成什么格式，由**这份编译器源码选入的模块**决定。构建脚本只传送输入和比较输出。仓库中两份编译器源码可以组合出四种主机与目标。

| 运行编译器的主机 | 生成 RV64I/Linux | 生成 x86-64/Windows |
|---|---|---|
| RV64I/Linux | r6 的 `release/Verto.elf` | 本目录的 `release/Windows.elf` |
| x86-64/Windows | Windows 编译器读入 r6 的 `release/Verto.vt` 得到 `RV64.exe` | 本目录的 `release/Verto.exe` |

本次初始构建机是 x86-64 Linux。[Guest.c](../../compiler-r6/tools/Guest.c) 运行第一行的 RV64I 编译器。第二行由 Wine 加载运行，生成的 PE 不依赖 Guest、Wine 或 RV64I。用第二行的 `RV64.exe` 分别编译两份源码，可以逐字节复原第一行的两个 ELF。见 [portability.py](../tests/portability.py)。

## 源码怎么读

1. [清单](../src/Modules) 复用 r6 的 [Main](../../compiler-r6/src/Main.vt)、[Core](../../compiler-r6/src/Core/Rewrite.vt)、语法、项目装配、依赖分析和机器状态规则。默认入口使用 v2 语法。历史程序仍可在外部名称行之后显式选择 `//%v1`。
2. [ProgramImage](../../compiler-r6/src/Compilation/Program.vt) 按程序声明选择字节流或状态编译。两条路径共享 [x64 编码器](../../compiler-x64/src/Target/ISA/X64/Instruction.vt)、[布局](../../compiler-x64/src/Target/ISA/X64/Assembly.vt) 与 [PE 写入器](../src/Target/Image/PE.vt)。
3. 字节流程序从 [BuildStream](../src/Target/Stream/Build.vt) 进入。运行时的分配、回收、延迟求值、相等和输出验证均在 [r6/Runtime](../../compiler-r6/src/Runtime/) 中，由普通规则和 Cell 描述。[SelectChange](../../compiler-x64/src/Target/Stream/Changes.vt) 选择数据操作，[SelectTransfer](../../compiler-x64/src/Target/Stream/Control.vt) 选择分支、调用、返回与服务请求。
4. [状态路径](../src/Target/State/Build.vt) 将共享机器计划变为 x64 的载入、比较、分支与存储。[选择规则](../../compiler-x64/src/Target/State/Selection.vt) 在访问前检查动态地址，写入前检查重叠区域内的值。此路径只链接状态传输和所选指令。
5. [Windows 服务](../src/Target/System/Windows/) 处理进程入口、内存提交、二进制传输和退出。编码器只理解寄存器、地址模式、指令和重定位。系统导入在 [Imports.vt](../src/Target/Image/Imports.vt) 中集中声明。

名称按含义分层。比如共享规则中的 `CurrentLimit` 表示已提交的上界，[生命周期映射](../../compiler-r6/src/Target/ABI/Lifetimes.vt) 把它交给 `Limit`，再由 [NativeHome](../../compiler-x64/src/Target/ABI/Homes.vt) 选择实际存储位置。Windows 申请新页时通过 `SpillAddress CurrentLimit` 访问它。改变位置只需改映射。修改另一种 ISA 时可以保留状态规则、运行时和 PE 格式中与架构无关的部分，需重新选择指令、寄存器、调用约定、机器类型与展开信息。

## PE 与 Win64 调用约定

- PE32+、AMD64、控制台子系统。文件对齐 512 字节，节对齐 4 KiB。`.rdata` 只读，`.text` 可读可执行。映像声明高熵 ASLR、动态基址和 NX，堆、状态窗口和语言栈均以读写权限分配。
- [入口](../src/Target/System/Windows/Process.vt) 保存 RBX、RBP、RSI、RDI 和 R12 至 R15，分配 392 字节原生帧。调用点的 RSP 对齐 16 字节，预留 32 字节影子空间，第五个参数位于 RSP+32。异常目录的 `RUNTIME_FUNCTION` 覆盖实际代码范围，`UNWIND_INFO` 描述每次入栈和空间分配。
- R14 从加载器修正的 DIR64 地址取得代码基址。R15 将数据偏移映射到实际分配区。语言调用用显式延续和跳转传递控制，只有系统 API 使用硬件 CALL。用户代码按实际字节长度排布，直接分支以位移字段后的地址为基准。
- 只导入 `KERNEL32.dll` 的 `GetStdHandle`、`ReadFile`、`WriteFile`、`GetLastError`、`VirtualAlloc`、`ExitProcess`。标准流按同步二进制文件或管道使用。输入接受短读、零字节 EOF、`ERROR_BROKEN_PIPE` 和 `ERROR_HANDLE_EOF`。短写只重试尚未确认的后缀。
- 字节流结果通过验证后才开始外部写入。语言求值失败返回 1 且无输出。操作系统在传输中途失败时，已由外部句柄接收的字节无法撤回。

## 存储与限制

| 存储 | 协议和上限 |
|---|---|
| 代码 | `.text` 的实际长度小于 16 MiB。超出时在输出映像前失败 |
| 字节流程序 | 预留 8 GiB 连续虚拟地址，初始提交固定区 32 MiB 和堆 1 MiB。可用堆上限由共享 [Quota](../../compiler-r6/src/Target/System/Quota.vt) 定为 7.75 GiB |
| 语言栈 | 从逻辑偏移 `0x02002000` 向上增长，检查上界 `0x02fff000`，保留一页容纳最后一组写入 |
| 常量和堆 | 原子区始于 `0x03000000`，堆始于 `0x04000000`。每个节点占 32 字节，回收和重用由共享运行时决定 |
| 状态程序 | 独立申请 8 KiB，仅对外暴露 32 个逻辑字和一个 4 KiB 窗口。不会预留字节流程序的 8 GiB 空间 |

目标是 64 位 Windows 控制台进程。程序需要足够的连续虚拟地址空间。签名、图形界面、32 位 Windows 和 ARM64 不在本次实现范围内。

## 状态程序的二进制接口

[传输代码](../src/Target/System/Windows/State.vt) 接收一个 4,352 字节的数据包，随后必须到达 EOF。管道写入方需关闭写端。输出同样为单个数据包。

| 文件偏移 | 内容 |
|---|---|
| 0 至 255 | 按 x0 到 x31 的顺序排列的 32 个无符号 64 位小端字 |
| 256 至 4351 | 逻辑地址 `0x02000000` 至 `0x02000fff` 的 4,096 字节 |

x0 固定为 0，x8 固定为 `0x02000800`。这些名字表示 Verto 公开的逻辑位置。RBX 指向保存这些值的数组。运算由真实的 x64 指令执行。x10 为退出码，x17 保留原状态协议中的值 93。退出通过 Windows 的 `ExitProcess` 完成。x28 和 x29 保存前两个结果探针，x30 和 x31 记录相应绑定。允许使用的临时位置由平台声明决定。

成功返回 0。动态写冲突返回 2，动态地址越界或未对齐返回 3。运行时选中的错误分支返回 10 加相应诊断编号。这些状态仍返回完整数据包。输入长度错误、固定寄存器不合法或系统服务失败返回 1。[state.py](../tools/state.py) 接受 `registers`、`memory_start` 和十六进制 `memory`，只显示请求的内存片段。转换器自身错误返回 125。

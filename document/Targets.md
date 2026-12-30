# 目标与互编

同一个 [Compiler](../Compiler/Project.vt) 可以生成三种编译器。[Build.vt](../Build.vt) 用普通规则为四个实例绑定目录。每个目录通过自己的 `Project.vt` 选择源码、声明词汇、导入和导出。

```verto
RV64I ~ => Target ["ISA/RV64I", "ABI", "System", "Image"]
LinuxX64 ~ => Target ["ISA/X64", "ABI/X64", "System/Linux", "Image/ELF"]
WindowsX64 ~ => Target ["ISA/X64", "ABI/X64", "System/Windows", "Image/PE"]
```

路径相对 `Compiler/Target`。目标名只在构建时选择工程。编译出的程序已经绑定所需规则。使用者给它一份源码或一条工程请求，就能得到对应平台的镜像。

## 顺着一次调用看边界

1. [Program.vt](../Compiler/Compilation/Program.vt) 从入口的定义环境取得程序。流式程序经 `Native` 生成操作，再调用 ISA 导出的 `BuildStream`。状态程序沿 [Resources.vt](../Compiler/Machine/Resources.vt) 调用 `CheckedPlan`，最后取得 `StateImage`。两个入口共享前端和机器状态的观察顺序。
2. **指令集**决定操作的编码和位置。RV64I 的[定长指令与包](../Compiler/Target/ISA/RV64I/Packet.vt)和 x64 的[变长指令](../Compiler/Target/ISA/X64/Assembly.vt)各自计算游标。两者都先用 [Insert](../Compiler/Structure/Name.vt) 记录标签，完成一次放置后再用 `IndexLabels` 建立可查询的表。x64 的运行时和[用户程序](../Compiler/Target/ISA/X64/Stream/Addresses.vt)各完成一次。把尚未建索引的记录直接交给 `Lookup` 会使最简单的恒等程序也无法链接。
3. **运行时 ABI**决定逻辑角色如何保存。[Lifetimes](../Compiler/Target/ABI/Lifetimes.vt) 把活跃值对应到角色。[RV64I](../Compiler/Target/ABI/Registers.vt) 将角色分配到物理寄存器，[x64](../Compiler/Target/ABI/X64/Homes.vt) 还使用固定值和栈槽。两个 x64 系统复用这份内部约定和[分派表](../Compiler/Target/ABI/X64/Dispatch.vt)。用户状态中的 32 个寄存器是逻辑编号，[Packet](../Compiler/Target/ABI/X64/Packet.vt) 为两个 x64 系统统一规定寄存器区、内存窗口、输入校验和退出字段。
4. **系统服务**负责进程入口、与操作系统交互时的调用约定、输入输出和内存扩展。以读入为例，[RV64I](../Compiler/Target/System/ByteService.vt) 用 `ecall`，[Linux x64](../Compiler/Target/System/Linux/Process.vt) 用 `syscall`，[Windows](../Compiler/Target/System/Windows/Process.vt) 用 Win64 调用导入的函数，维护栈对齐和影子空间。外部 ABI 随服务实现变化。共享的 [Runtime](../Compiler/Runtime/Stream.vt) 只处理请求和完成的前缀。
5. **镜像格式**决定入口、段、重定位和补齐。x64 的[流式](../Compiler/Target/ISA/X64/Stream/Build.vt)和[状态](../Compiler/Target/ISA/X64/State/Build.vt)入口都调用 `Executable` 和 `FilePadding`。[ELF64 PIE](../Compiler/Target/Image/ELF/Headers.vt) 不需要末尾填充，[PE32+](../Compiler/Target/Image/PE/Headers.vt) 需要文件对齐、导入表及展开信息。RV64I 的 [ELF](../Compiler/Target/Image/ELF.vt) 还用固定地址、数据段和指令包位置参与放置，单换 ELF 文件头无法得到另一个架构的程序。

## 哪些绑定可以替换

从 Linux x64 换到 Windows x64 时，ISA 和内部 ABI 都不动。只替换系统和镜像，编译器的其他输入保持相同。单独替换其中一项则会遇到两条相反方向的引用。

| 使用者 | 从对方导入 | 它决定什么 |
|---|---|---|
| [Windows 服务](../Compiler/Target/System/Windows/Project.vt) | `Image.ImportSlot` | 调用哪一个导入表槽 |
| [PE 镜像](../Compiler/Target/Image/PE/Project.vt) | `Services.WindowsUnwind` | 如何根据入口实际保存的寄存器恢复调用者 |

表中的点表示引用来源。源码仍按普通导入使用规则名。循环引用沿用[工程绑定](Project.md)的前向引用机制。另一个例子是 x64 的 `ReadRole` 和 `WriteRole`，它们需要 x64 的寄存器与栈槽约定，不能用 RV64I 的 `Pinned` 表替代。

[绑定测试](../test/targets.py) 提供所有源码，在 Linux x64 的四项选择中每次只替换一项。对照组必须重建相同的编译器，四种不相容组合都必须失败且无输出。缺文件会返回文件请求，也会使测试失败。工程装配能发现缺少导出的情况。两个同名实现若对寄存器保存或内存布局有不同假设，仍需运行测试。

[服务测试](../test/service.py) 只替换本机的系统服务绑定。它沿用系统的进程、内存和状态规则，用[两份脚本](../test/runtime/Memory/Bytes.vt)限制实际读写的长度，检查重试、短传输和部分提交之后的失败。

## x86-64 原生自举

在可信的源码树里运行 [bootstrap.py](../tool/bootstrap.py)。只需要本机的种子、Python 3.9 或更新版本及其标准库。Linux 使用 `python3 tool/bootstrap.py --verify`，Windows 使用 `python tool/bootstrap.py --verify`。

| 宿主 | 本机种子 | 工程目标 | 第三代编译器 |
|---|---|---|---|
| Linux x86-64 | `tool/seed-linux-x64` | `LinuxX64` | `build/LinuxX64/verto` |
| Windows x86-64 | `tool/seed-windows-x64.exe` | `WindowsX64` | `build/WindowsX64/Verto.exe` |

1. 宿主直接启动本机种子，发送目标名和 `Build.vt`。编译器按[工程协议](Project.md)请求文件。每次收到一批键，宿主按顺序追加原始字节。协议的成功回复以零字节开头，余下部分就是第一代本机程序。
2. 用第一代从头请求文件并构建第二代，再由第二代构建第三代。三次的完整输入和可执行文件都必须逐字节一致。各代保存在不同目录，验证结束后只留下第三代。第三代还要编译并实际运行 `Reverse`，检查包含全部 256 种字节的跨批次输入。
3. `--verify` 额外比较本机种子和第三代。修改编译器时可先省略该开关检查三代是否稳定。脚本不会替换仓库中的种子。

两个自举工程只请求文件。脚本缺省拒绝生成器请求。只有可信的本机工程才可以通过 `--generators` 显式允许执行生成器。生成器、编译器和示例都以当前用户权限运行。

## 宿主与输出目标

从这两个问题就能确定每个编译器的用途。哪个系统负责加载它？它把收到的程序编成哪种镜像？例如，Linux 上的 `verto` 编译 `WindowsX64` 工程，得到一个能在 Linux 上运行、输出 PE 的编译器。把 `RV64I` 工程交给它，得到的 PE 就是在 Windows 上生成 RV64I 代码的编译器。

```sh
python tool/bootstrap.py --target RV64I --goal Reverse
```

这里宿主自动选择。脚本用第三代编译器构建 `RV64I` 工程，得到本机的 `to-RV64I` 或 `to-RV64I.exe`。然后用它构建 `Reverse`，将镜像写到 `build/<宿主>/RV64I/Reverse.elf`。选择 `LinuxX64` 或 `WindowsX64` 时流程相同。交叉产物不会被当成本机程序执行。

## 验证

`python -Bu test/verify.py` 在任一宿主运行全套验证。CI 的两个任务分别只检出自己的种子。仓库仅保存本机 ELF 和 PE 两个种子。

1. [独立复现](../test/reproduce.py) 在空目录中运行第一代的副本，单独编码请求，按实际访问顺序供给文件。核对完整请求和编译器镜像后，现场编译并执行交换规则。
2. [原生测试](../test/verify.py) 直接启动本机程序。首错、堆和访问顺序由临时编译器加入[运行时观察](../test/runtime/Observe.vt)与[状态事件](../test/machine/Trace.vt)。普通编译器不含探针。状态测试逐次核对普通版与带探针版本的完整状态和退出码，随机样本直接检查普通版本。
3. [互编](../test/targets.py) 在每台宿主上构建三个本机编译器，再让每个编译器分别编译三份工程请求。每台生成九个镜像，共十八次生成。其中六个镜像可在两种 x64 宿主上运行，另外三个是 RV64I 输出。每台都逐字节核对自己的那一行，并独立检查 ELF、PE、段、入口和目标架构。
4. [机器状态](../test/compatibility.py) 将同一组源码交给三个本机编译器。检查拒绝行为、诊断、RV64I 指令宽度和 ADDI 立即数编码。在本机执行状态程序，与独立的预期值比较。
5. [CI](../.github/workflows/verify.yml) 按固定顺序对工程请求和九个镜像、机器程序和诊断、完整输入输出状态与退出码分别计算 SHA-256，比较两台宿主产生的三组摘要。任何一组缺失或不同均失败。比较只传递摘要。

RV64I 仅作为交叉目标。两台主机产出相同字节可以确认编译结果可复现。执行语义仍需在真正的 RV64I 环境中检验。

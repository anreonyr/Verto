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

## x86-64 原生构建与自举

在可信的源码树中运行 [Linux 入口](../tool/build) 或 [Windows 入口](../tool/build.ps1)。Linux x86-64 使用 Bash、GNU coreutils、`cmp` 和 `/proc/uptime`。Windows x86-64 使用系统自带的 Windows PowerShell 5.1 和 .NET。下文用 `./tool/build` 表示 Linux 命令，在 Windows 上换成 `.\tool\build.ps1` 并保留参数。构建、自举和种子复现不调用 Python。

| 宿主 | 本机种子 | 工程目标 | 本机编译器 |
|---|---|---|---|
| Linux x86-64 | `tool/seed-linux-x64` | `LinuxX64` | `build/LinuxX64/verto` |
| Windows x86-64 | `tool/seed-windows-x64.exe` | `WindowsX64` | `build/WindowsX64/Verto.exe` |

### 第一条规则从哪里来

如果构建驱动自己也依赖工程装配，第一次运行就需要另一个驱动。现有种子已经接受[独立源文件](Language.md)，所以两端先把 [tool/Build.vt](../tool/Build.vt) 的原始字节交给种子，生成临时本机程序。该文件首行为空，没有外部名称。根目录的 [Build.vt](../Build.vt) 仍是用户工程的入口，二者在不同阶段读取。仓库不保存驱动镜像，也不需要一份参与启动的模块清单。

现有流式程序通过标准输入接收完整字节串，再一次性交出完整结果。一次规则调用可以算出该读哪个文件，却无法在这次调用里获得文件系统的回复。所以驱动把**尚未完成的替换**和服务请求一起交出。服务完成后，宿主将那段字节原样放在回复前，重新运行驱动。宿主无需解释这段字节。

| 原有职责 | 决定它的规则或服务 |
|---|---|
| 选定本机种子，启动临时驱动 | Linux 和 Windows 分别选择自己的种子并执行，传入本机目标和用户参数 |
| 决定构建哪个编译器、是否继续构建用户工程 | `Options`、`Checked`、`Name` 和 `Published`。目标内部的绑定由根工程决定 |
| 找到依赖、确定先后次序 | 编译器原有的 [Request.vt](../Compiler/Project/Request.vt) 给出下一批键，驱动不扫描目录 |
| 记录完整请求、检查重复、追加文件 | `Frame`、`Fresh`、`Supply` 和 `Received`。每轮重新从构建脚本开始 |
| 选择是否运行生成器、解码二进制输入 | `Reply`、`Producer` 和 `Decode`。生成器和编译器共用同一项进程服务 |
| 判断不动点、拒绝周期、检查请求一致性 | `Completed`、`Fixed`、`Earlier` 和 `Cycle` 决定比较哪两个对象、何时结束 |
| 路径检查、读写、执行权限、进程、时限、清理和原子替换 | 系统服务只能在对应平台观察或改变这些状态 |

例如，编译器索取两个文件时，`Requested` 交出第一个键，同时保留已读键和第二个键。读回第一个文件后，`AppendInput` 追加带长度的键和内容。等这一批用尽，`Supply` 再次调用编译器。文件、程序和结果都可以包含零字节。

### 服务边界

服务请求的头部依次是操作、两个操作数和十进制长度，四个字段都以零字节结束。长度只划定要保留的字节串，余下部分是写入的数据。它与[编译器的工程协议](Project.md)分离。文件和可执行镜像保存在本次调用的临时目录中，驱动通过名字引用，宿主不拼接命令行执行源码。

| 操作 | 系统动作 | 追加给驱动的结果 |
|---|---|---|
| `R` | 从工程目录读取文件 | 原始内容 |
| `W`、`A` | 覆盖或追加临时文件 | 空串 |
| `X` | 运行临时程序，另一个临时文件作为标准输入 | 标准输出 |
| `C` | 完整比较两个临时文件 | 相同为 1，否则为 0 |
| `P` | 在构建目录内原子替换目标文件 | 空串 |
| `L` | 输出驱动提供的比较记录 | 空串 |
| `D`、`E` | 正常结束或报告错误 | 结束进程 |

首次调用的输入以 `+` 开始，后接本机目标和各参数，每项以零字节结束。平台只负责把已有命令行传给驱动。每次服务完成都会重新启动一次临时程序，文件数越多，进程启动开销越明显。可执行代码以调用者权限运行，只应构建可信源码。

### 日常构建

`./tool/build`（或 `make`）让种子编译一次选定的工程。驱动发送目标名和 `Build.vt`，按[工程协议](Project.md)逐批供给文件。成功回复以零字节开头，其余字节作为编译器写入构建目录。只有指定 `--goal` 才会用它继续构建用户工程。反转示例的运行检查属于 `python -Bu test/verify.py smoke`。

### 自举验证

`./tool/build --verify`（或 `make selfhost`）从种子开始。固定本机工程和源码，记用编译器 `C` 编译该工程的结果为 `F(C)`。每次都从 `Build.vt` 开始重新发现输入，完整请求必须逐字节一致。

- 若 `F(C) = C`，本轮运行的编译器已能逐字节生成自身。将结果原子替换到构建目录并停止。种子本身也可能满足等式。
- 若结果不同，下一轮运行 `F(C)`。中间镜像只写在临时目录。见过的非相邻镜像再次出现表示循环，不能算作收敛。每次比较都检查完整字节，既不按文件长度判定相等，也不依赖散列工具。
- 输入变化、循环、进程错误或超时都会中止验证，保留原有构建产物。一次驱动调用的所有轮次和文件请求共享 15 分钟的时间预算。每个子进程只获得剩余时间，原子替换前再次检查截止时间。

### 种子复现

`./tool/build --reproduce`（或 `make reproduce`）用仓库种子的临时副本独立发起一次构建。生成的编译器必须与该种子逐字节相同，随后现场编译并执行交换规则。临时文件在退出时清理，不读取或发布日常构建的编译器。三个命令都不会改写种子。

修改编译器后，新的不动点可以与仓库种子不同。[回归测试](../test/fixedpoint.py)在临时源码树里给 x64 后端加一条冗余移动指令。首次构建改变编译器，下一轮新的后端改变它生成的机器码。自举应当继续到镜像稳定。此时单独运行 `python -Bu test/verify.py matrix`（或 `make matrix`）会从当前源码重新求得不动点，再执行互编与机器状态验证。它不要求新编译器与旧种子相同。对同一份变体源码单独复现旧种子则应失败。

两个自举工程只请求文件。脚本缺省拒绝生成器请求。只有可信的本机工程才可以通过 `--generators` 显式允许执行生成器。生成器、编译器和示例都以当前用户权限运行。

## 宿主与输出目标

从这两个问题就能确定每个编译器的用途。哪个系统负责加载它？它把收到的程序编成哪种镜像？例如，Linux 上的 `verto` 编译 `WindowsX64` 工程，得到一个能在 Linux 上运行、输出 PE 的编译器。把 `RV64I` 工程交给它，得到的 PE 就是在 Windows 上生成 RV64I 代码的编译器。

```sh
./tool/build --target RV64I --goal Reverse
```

这里宿主自动选择。日常构建用本机种子直接编译 `RV64I` 工程，得到本机的 `to-RV64I` 或 `to-RV64I.exe`。然后用它构建 `Reverse`，将镜像写到 `build/<宿主>/RV64I/Reverse.elf`。选择 `LinuxX64` 或 `WindowsX64` 时流程相同。如果同时指定 `--verify`，先验证本机编译器收敛，再用收敛的编译器构建交叉目标。交叉产物不会被当成本机程序执行。

## 验证

Python 3.9 以上版本用于回归测试。运行 `python -Bu test/verify.py` 执行全套验证。CI 的两个任务分别只检出自己的种子。仓库仅保存本机 ELF 和 PE 两个种子。

1. CI 先限制可执行文件搜索路径，在找不到 Python 时完成交叉构建、种子复现和不动点验证。测试阶段另用[独立实现](../test/reproduce.py)核对种子，将它的完整请求与互编测试的本机请求逐字节比较。覆盖立即收敛、多轮收敛、输入变化、非相邻循环和失败时保留原产物。
2. [原生测试](../test/verify.py) 直接启动本机程序。首错、堆和访问顺序由临时编译器加入[运行时观察](../test/runtime/Observe.vt)与[状态事件](../test/machine/Trace.vt)。普通编译器不含探针。状态测试逐次核对普通版与带探针版本的完整状态和退出码，随机样本直接检查普通版本。
3. [互编](../test/targets.py) 在每台宿主上构建三个本机编译器，再让每个编译器分别编译三份工程请求。每台生成九个镜像，共十八次生成。其中六个镜像可在两种 x64 宿主上运行，另外三个是 RV64I 输出。每台都逐字节核对自己的那一行，并独立检查 ELF、PE、段、入口和目标架构。
4. [机器状态](../test/compatibility.py) 将同一组源码交给三个本机编译器。检查拒绝行为、诊断、RV64I 指令宽度和 ADDI 立即数编码。在本机执行状态程序，与独立的预期值比较。
5. [CI](../.github/workflows/verify.yml) 按固定顺序对工程请求和九个镜像、机器程序和诊断、完整输入输出状态与退出码分别计算 SHA-256，比较两台宿主产生的三组摘要。任何一组缺失或不同均失败。比较只传递摘要。

RV64I 仅作为交叉目标。两台主机产出相同字节可以确认编译结果可复现。执行语义仍需在真正的 RV64I 环境中检验。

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
4. **系统服务**负责进程入口、与操作系统交互时的调用约定、输入输出和内存扩展。以读入为例，[RV64I](../Compiler/Target/System/ByteService.vt) 用 `ecall`，[Linux x64](../Compiler/Target/System/Linux/Process.vt) 用 `syscall`，[Windows](../Compiler/Target/System/Windows/Process.vt) 用 Win64 调用导入的函数，维护栈对齐和影子空间。外部 ABI 随服务实现变化。共享的[进程绑定](../Process/Binding/Stream.vt) 只处理请求和完成的前缀。
5. **镜像格式**决定入口、段、重定位和补齐。x64 的[流式](../Compiler/Target/ISA/X64/Stream/Build.vt)和[状态](../Compiler/Target/ISA/X64/State/Build.vt)入口都调用 `Executable` 和 `FilePadding`。[ELF64 PIE](../Compiler/Target/Image/ELF/Headers.vt) 不需要末尾填充，[PE32+](../Compiler/Target/Image/PE/Headers.vt) 需要文件对齐、导入表及展开信息。RV64I 的 [ELF](../Compiler/Target/Image/ELF.vt) 还用固定地址、数据段和指令包位置参与放置，单换 ELF 文件头无法得到另一个架构的程序。

## 名称、位置与重定位

[GroupRows](../Compiler/Compilation/Loop.vt) 先完整检查每一条规则，再按名称查找定义。它和标签放置共用 [Insert、IndexBy 与 Lookup](../Compiler/Structure/Name.vt)。查询时只展开选中的桶，完整的键决定是否同名。定义用 `AddRow` 收集同名分支，`Rules` 恢复匹配顺序。位置用 `Put` 拒绝重复标签。不同名称仍可[共享同一段代码](../Compiler/Evaluation/Sharing.vt)，名称的同一性由名称本身决定。

x64 放置相对跳转时已知前缀、目标名称和下一条指令的位置，可以先写出 `With [Rel32, [prefix, key, next]]`。等位置表确定后，[EmitInstructions](../Compiler/Target/ISA/X64/Assembly.vt) 将表和剩余输出交给每个尚未完成的调用。直接跳转必须找到位置，作为数据传递的[名称](../Compiler/Target/ISA/X64/Stream/Emission.vt)可以保留零偏移。运行时用 `Append` 先读完当前字节串的外层结构，用户代码用 `PrefixBytes` 先交付已知前缀。[布局测试](../test/layout.py) 用在尾部失败的字节串区分这两种顺序。

## 哪些绑定可以替换

从 Linux x64 换到 Windows x64 时，ISA 和内部 ABI 都不动。只替换系统和镜像，编译器的其他输入保持相同。单独替换其中一项则会遇到两条相反方向的引用。

| 使用者 | 从对方导入 | 它决定什么 |
|---|---|---|
| [x64 调用入口](../Compiler/Target/ISA/X64/Stream/Services.vt) | `Image.HeaderSize`、`Image.CheckImage` 和 `Services.SignatureOffset` | 如何找到代码段并检查第二入口 |
| [Windows 服务](../Compiler/Target/System/Windows/Project.vt) | `Image.ImportSlot` | 调用哪一个导入表槽 |
| [PE 镜像](../Compiler/Target/Image/PE/Project.vt) | `Services.WindowsUnwind` | 如何根据入口实际保存的寄存器恢复调用者 |

表中的点表示引用来源。源码仍按普通导入使用规则名。循环引用沿用[工程绑定](Project.md)的前向引用机制。另一个例子是 x64 的 `ReadRole` 和 `WriteRole`，它们需要 x64 的寄存器与栈槽约定，不能用 RV64I 的 `Pinned` 表替代。

[绑定测试](../test/targets.py) 提供所有源码，在 Linux x64 的四项选择中每次只替换一项。对照组必须重建相同的编译器，四种不相容组合都必须失败且无输出。缺文件会返回文件请求，也会使测试失败。工程装配能发现缺少导出的情况。两个同名实现若对寄存器保存或内存布局有不同假设，仍需运行测试。

[服务测试](../test/service.py) 只替换本机的系统服务绑定。它沿用系统的进程、内存和状态规则，用[两份脚本](../test/runtime/Memory/Bytes.vt)限制实际读写的长度，检查重试、短传输和部分提交之后的失败。

## x86-64 原生构建与自举

在可信的源码树根目录直接运行本机种子。下文列出 Linux 命令，Windows 使用 `.\tool\seed-windows-x64.exe` 和相同参数。构建、自举、种子复现与获准的生成器共用一个进程。无需解释器、命令行工具或另一端的种子。

| 宿主 | 本机种子 | 工程目标 | 本机编译器 |
|---|---|---|---|
| Linux x86-64 | `tool/seed-linux-x64` | `LinuxX64` | `build/LinuxX64/verto` |
| Windows x86-64 | `tool/seed-windows-x64.exe` | `WindowsX64` | `build/WindowsX64/Verto.exe` |

### 读一个文件时，什么必须离开规则

[驱动](../Compiler/Driver/Build.vt) 是编译器导入的普通工程，随编译器一起复现。以一批文件中的第一个键为例，`Requested` 已经知道了工程、读过的键、这一批尚未读的键以及先前取得的内容。只有新文件的字节还没有来源。

```verto
Read [path, next] => [['R' : path] : next]
Requested [job, seen, packet, [key :: [_ : _], pending]]
    => Read [Fresh [key, seen], [Received, job, seen, packet, key, pending]]
```

`[Received, job, seen, packet, key, pending]` 与 [With](../Sequence/Tree.vt) 构造的部分应用具有同一形状。[适配规则](../Process/Adapter.vt)匹配头部的 `R`，直接调用 `read path`。尾部作为 `Reply` 的普通参数存活。文件返回后，`Drive [pending : bytes] => pending bytes` 将字节交给原来的规则。即使输入引发回收，尚未观察的参数也可以保留原先的共享关系。整个过程无需给每一种后续工作编号、复制参数或重新启动驱动。

| 需要决定的事 | 所在位置 |
|---|---|
| 选择本机、目标、工程、生成器权限 | 两端提供命令行字节和宿主标记。`Options`、`Checked`、`Name` 和根工程决定后续绑定 |
| 发现依赖并确定顺序 | [工程请求](../Compiler/Project/Request.vt)返回下一批键。`Fresh` 排除重复，`Received` 留下记录，批次结束时 `Assemble` 按原顺序连接 |
| 编译和生成 | `Reply` 区分镜像、文件请求和生成器。`Decode` 顺序还原二进制输入，两类程序共用 `Run` |
| 比较输入和历代镜像 | `Completed`、`Fixed`、`Earlier` 通过普通重复变量比较完整字节。取消临时槽、追加和文件比较操作 |
| 打开文件、分配内存、切换代码页权限、计时、原子发布 | [Linux](../Compiler/Target/System/Linux/Files.vt) 系统调用和 [Windows](../Compiler/Target/System/Windows/Files.vt) Kernel32 接口 |

### 服务边界

[编译器入口](../Compiler/Main.vt)只选择一个已定义的规则。工程将 [Process](../Process/Project.vt) 的 `Run` 导入为 `RunProcess`。

```verto
Platform ~ => Start
Start services => RunProcess [Drive, services]
```

[入口绑定](../Process/Binding/Connect.vt)给该规则传入 `[main, input, output, args, self, read, publish, run, log, fail]`。第一项是工程指定的入口，其余是[可调用的名称](../Process/Binding/Calls.vt)。可以只匹配其中几项。下面的独立程序无参数运行时读完标准输入并写回。它没有导入任何请求协议。

```verto
Platform ~ => Copy
Copy [main, input, output : _] => output main input ~
Main bytes => bytes
```

[Process.Run](../Process/Adapter.vt) 决定怎样使用这些名称。

- `args ~` 为空时，先读取完整输入，再把结果交给 `main`，最后验证并写出完整结果。无参数的进程使用标准流，进程内调用使用内存。RV64I 只提供字节流。
- x64 有参数时，`args ~` 返回宿主标记 `L` 或 `W` 和以零字节结束的参数。`output bytes` 仍写标准输出。读取参数和宿主回复共用一个输入游标，适配规则先取得参数再请求宿主服务。
- 只有适配规则约定首次调用 `command [~ : args]`，把返回值拆成 `[request : saved]`，再用 `command [saved : bytes]` 继续。下表中的首字节由 `Offer` 匹配，系统收到的是所选调用及其数据。规则可直接调用服务，完全跳过这张表。

| 驱动给出的请求 | 适配规则调用 | 结果 |
|---|---|---|
| `['S']` | `self ~` | 当前镜像。Linux 读 `/proc/self/exe`，Windows 用 `GetModuleFileNameW` 定位 |
| `['R' : path]` | `read path` | 相对路径的原始文件内容 |
| `['X', image, input]` | `run [image, input]` | 同宿主流式镜像的输出 |
| `['P', path, bytes]` | `publish [path, bytes]` | 独占创建同目录临时文件，写完关闭后原子替换，返回空串 |
| `['L' : text]` | `log text` | 向标准错误写消息及换行，返回空串 |
| `['D' : text]` | 有消息时调用 `log text` | 成功结束 |
| `['E' : text]` | 先 `log text` 再 `fail ~` | 失败结束 |

迁移旧驱动时，将先 `output path` 再 `read ~` 的两步合并为 `read path`。日志直接调用 `log text`。发布和执行改用两个普通字段，删除手工插入的分隔符和长度。工程请求包本身的编码保持不变。文件、执行和日志调用需要带启动参数的 x64 宿主。

[进程内调用](../Compiler/Target/ISA/X64/Stream/Services.vt) 只支持本项目约定的同宿主 x64 流式镜像。检查格式、长度、架构与入口标记后，把位置无关的代码复制到可写不可执行的独立区域，再切换为只读可执行。被调用方从第二入口取得内存输入输出区、独立的原生帧和新堆。Windows 的分配与失败退出地址来自调用方。完成后释放被调用方的堆、恢复调用方的寄存器和代码区权限。这里无需装载第三方库或解析任意可执行文件的重定位。

每个方向的服务缓冲区上限为 32 MiB，代码区为 16 MiB。双字段调用的两段数据和一个内部分隔字节必须放入一次请求。字段边界独立保存，路径中的零字节会被拒绝。运行期间需保留历代镜像用于检测循环，堆仍受[原有配额](../Compiler/Target/System/Quota.vt)限制。操作系统必须允许进程内生成代码。服务不提供沙箱，路径检查按可信、无并发替换的源码树设计。

### 日常构建

`./tool/seed-linux-x64 --build`（或 `make`）让种子编译一次选定的工程。驱动发送目标名和 `Build.vt`，按[工程协议](Project.md)逐批供给文件。成功回复以零字节开头，其余字节作为编译器写入构建目录。只有指定 `--goal` 才会用它继续构建用户工程。反转示例的运行检查属于 `python -Bu test/verify.py smoke`。

### 自举验证

`./tool/seed-linux-x64 --verify`（或 `make selfhost`）从种子开始。固定本机工程和源码，记用编译器 `C` 编译该工程的结果为 `F(C)`。每次都从 `Build.vt` 开始重新发现输入，完整请求必须逐字节一致。

- 若 `F(C) = C`，本轮运行的编译器已能逐字节生成自身。将结果原子替换到构建目录并停止。种子本身也可能满足等式。
- 若结果不同，下一轮运行 `F(C)`。中间镜像作为普通值保留在内存中。见过的非相邻镜像再次出现表示循环，不能算作收敛。每次比较都检查完整字节，既不按文件长度判定相等，也不依赖散列工具。
- 输入变化、循环、服务错误或超时都会中止验证，保留原有构建产物。一次驱动调用的所有轮次和文件请求共享 15 分钟的时间预算。Linux 使用进程闹钟，Windows 使用一次性计时器。

### 种子复现

`./tool/seed-linux-x64 --reproduce`（或 `make reproduce`）直接由仓库种子独立发起一次构建。生成的编译器必须与该种子逐字节相同，随后现场编译并执行交换规则。此过程不读取或发布日常构建的编译器。三个命令都不会改写种子。

修改编译器后，新的不动点可以与仓库种子不同。[回归测试](../test/fixedpoint.py)在临时源码树里给 x64 后端加一条冗余移动指令。首次构建改变编译器，下一轮新的后端改变它生成的机器码。自举应当继续到镜像稳定。此时单独运行 `python -Bu test/verify.py matrix`（或 `make matrix`）会从当前源码重新求得不动点，再执行互编与机器状态验证。它不要求新编译器与旧种子相同。对同一份变体源码单独复现旧种子则应失败。

两个自举工程只请求文件。驱动缺省拒绝生成器请求。只有可信的本机工程才可以通过 `--generators` 显式允许执行生成器。生成器、编译器和示例都以当前用户权限运行。

## 宿主与输出目标

从这两个问题就能确定每个编译器的用途。哪个系统负责加载它？它把收到的程序编成哪种镜像？例如，Linux 上的 `verto` 编译 `WindowsX64` 工程，得到一个能在 Linux 上运行、输出 PE 的编译器。把 `RV64I` 工程交给它，得到的 PE 就是在 Windows 上生成 RV64I 代码的编译器。

```sh
./tool/seed-linux-x64 --target RV64I --goal Reverse
```

这里宿主自动选择。日常构建用本机种子直接编译 `RV64I` 工程，得到本机的 `to-RV64I` 或 `to-RV64I.exe`。然后用它构建 `Reverse`，将镜像写到 `build/<宿主>/RV64I/Reverse.elf`。选择 `LinuxX64` 或 `WindowsX64` 时流程相同。如果同时指定 `--verify`，先验证本机编译器收敛，再用收敛的编译器构建交叉目标。交叉产物不会被当成本机程序执行。

<a name="acceptance"></a>

## 验证

[Alpha 规范](Specification.md#s23)规定可观察行为。发布验收还检查同一提交中的源码、两份种子和文档示例能否相互复现。请从可信的干净检出开始，在仓库根目录运行本机命令。下表给出可分别复查的步骤。独立复现放在日常构建之前，便于确认它不依赖已有产物。

| 检查 | 运行方式 | 通过条件 |
|---|---|---|
| 种子复现 | 本机种子加 `--reproduce` | 报告 `seed OK`，不发布编译器 |
| 日常构建 | 本机种子加 `--build` | 得到[本机编译器](#x86-64-原生构建与自举)，能编译[第一个独立程序](Language.md)，输入 `abcd` 得到 `dcba` |
| 工程与自举 | 本机种子加 `--verify --goal Reverse` | 到达不动点，运行 Reverse，输入无换行的 `otreV` 得到 `Verto` |
| 本机回归 | Linux 用 `python3 -Bu test/verify.py`，Windows 用 `python -Bu test/verify.py` | 所有测试通过，源码与种子保持不变 |
| 双端比较 | 同一提交的 [CI](../.github/workflows/verify.yml) | 两端原生任务及 compare 均通过 |

回归测试需要 Python 3.9 或更高版本。单独加 `smoke` 可检查[指南示例和工程示例](../test/examples.py)。完整本机回归只覆盖当前宿主。CI 另在两个干净检出中各保留本机种子，先运行隔离测试，再运行本机回归并比较结果。

1. [隔离测试](../test/ports.py) 直接启动种子，清空其 `PATH`，并用 Linux 进程数限制或 Windows 作业对象禁止创建子进程。此条件下必须完成交叉构建、种子复现和不动点验证。测试阶段另用[独立实现](../test/reproduce.py)核对种子，将它的完整请求与互编测试的本机请求逐字节比较。覆盖立即收敛、多轮收敛、输入变化、非相邻循环和失败时保留原产物。
2. [原生测试](../test/verify.py) 直接启动本机程序。首错、堆和访问顺序由临时编译器加入[运行时观察](../test/runtime/Observe.vt)与[状态事件](../test/machine/Trace.vt)。普通编译器不含探针。状态测试逐次核对普通版与带探针版本的完整状态和退出码，随机样本直接检查普通版本。
3. [互编](../test/targets.py) 在每台宿主上构建三个本机编译器，再让每个编译器分别编译三份工程请求。每台生成九个镜像，共十八次生成。其中六个镜像可在两种 x64 宿主上运行，另外三个是 RV64I 输出。每台都逐字节核对自己的那一行，并独立检查 ELF、PE、段、入口和目标架构。
4. [机器状态](../test/compatibility.py) 将同一组源码交给三个本机编译器。检查拒绝行为、诊断、RV64I 指令宽度和 ADDI 立即数编码。在本机执行状态程序，与独立的预期值比较。
5. [CI](../.github/workflows/verify.yml) 按固定顺序对工程请求和九个镜像、机器程序和诊断、完整输入输出状态与退出码分别计算 SHA-256，比较两台宿主产生的三组摘要。任何一组缺失或不同均失败。比较只传递摘要。

RV64I 仅作为交叉目标。两台主机产出相同字节可以确认编译结果可复现。执行语义仍需在真正的 RV64I 环境中检验。

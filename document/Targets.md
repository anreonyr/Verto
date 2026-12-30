# 目标与互编

同一个 [Compiler](../Compiler/Project.vt) 可以生成三种编译器。[Build.vt](../Build.vt) 用普通规则为四个实例绑定目录。每个目录通过自己的 `Project.vt` 选择源码、声明词汇、导入和导出。

```verto
Compiler ~ => Target ["ISA/RV64I", "ABI", "System", "Image"]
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

[绑定测试](../test/cross.py) 提供所有源码，在 Linux x64 的四项选择中每次只替换一项。对照组必须重建相同的编译器，四种不相容组合都必须失败且无输出。缺文件会返回文件请求，也会使测试失败。工程装配能发现缺少导出的情况。两个同名实现若对寄存器保存或内存布局有不同假设，仍需运行测试。

[内存服务测试](../test/runtime/Memory/Project.vt) 展示了只换一项的可行情况。它沿用 RV64I 的进程、内存和状态规则，把字节读写换成内存窗口，沿用原有的 ISA、ABI 和镜像工程。

## x86-64 原生自举

在可信的源码树里运行 [bootstrap.py](../tool/bootstrap.py)。只需要本机的种子、Python 3.9 或更新版本及其标准库。Linux 使用 `python3 tool/bootstrap.py --verify`，Windows 使用 `python tool/bootstrap.py --verify`。

| 宿主 | 本机种子 | 工程目标 | 第三代编译器 |
|---|---|---|---|
| Linux x86-64 | `tool/seed-linux-x64` | `LinuxX64` | `build/LinuxX64/verto` |
| Windows x86-64 | `tool/seed-windows-x64.exe` | `WindowsX64` | `build/WindowsX64/Verto.exe` |

1. 宿主直接启动本机种子，发送目标名和 `Build.vt`。编译器按[工程协议](Project.md)请求文件。每次收到一批键，宿主按顺序追加原始字节。协议的成功回复以零字节开头，余下部分就是第一代本机程序。
2. 用第一代从头请求文件并构建第二代，再由第二代构建第三代。三次的完整输入和可执行文件都必须逐字节一致。各代保存在不同目录，验证结束后只留下第三代。第三代还要编译并实际运行 `Reverse`，检查包含全部 256 种字节的跨批次输入。
3. `--verify` 额外比较本机种子和第三代。修改编译器时可先省略该开关检查三代是否稳定。脚本不会替换仓库中的种子。

这两个工程只请求文件。脚本拒绝生成器请求，避免把工程提供的生成器当作宿主程序执行。编译器和示例本身以当前用户权限运行。原生 CI 每个任务只检出一个种子、脚本、构建入口和源码，完全不需要 RV64I 执行器、C 工具链或已有的 `.in`。

## 独立复现种子与互编

两份 x64 种子来自 [#40 合入时的源码](https://github.com/anreonyr/Verto/commit/880cc6917c2118f613dd78abd9f0eb5323a68e53)。可在下述 Linux 环境执行 `make -j2 reproduce-seeds`，从 RV64I 种子交叉构建并逐字节核对这两份文件。这个检查独立于日常原生自举。更新种子前应核对两条路径的结果。

### 从 RV64I 种子构建

在 Linux x86-64 上，先满足 [README](../README.zh-CN.md) 的构建要求，另需 Python 3。

```sh
make -j2 targets
printf '\nMain [a, b] => [b, a]\n' | build/verto > build/swap
chmod +x build/swap
printf AB | build/swap
```

应输出 `BA`。初始种子和三个交叉编译入口都运行在仓库的 RV64I 执行器内。

| 工程目标 | 运行在 RV64I 的编译器 | 完整工程请求 | 同平台编译器 |
|---|---|---|---|
| Compiler | build/Verto.elf | build/Verto.in | build/Verto.elf |
| LinuxX64 | build/LinuxX64.elf | build/LinuxX64.in | build/verto |
| WindowsX64 | build/WindowsX64.elf | build/WindowsX64.in | build/Verto.exe |

[供给程序](../tool/supply.c) 逐轮响应文件请求，留下这次构建的完整输入。[replay.py](../tool/replay.py) 把同一份输入交给相应的交叉编译器，检查成功回复并取出镜像。没有额外的源码发布步骤。完整输入由构建生成，不随仓库存放。通用供给程序中的生成器仍在 RV64I 执行器内运行，这三个编译器工程都只请求文件。

## 验证

```sh
make -j2 verify
python3 -m pip install unicorn==2.1.4
make cross
JOBS=3 make matrix
```

- `verify` 覆盖默认 RV64I 自举、种子对比、独立构建以及语言、工程、布局、服务和堆回归。它不依赖 Unicorn。
- `cross` 比较实际请求的文件，检查平台绑定、流式错误和状态程序。x64 状态输入为 32 个小端 64 位逻辑寄存器和 4096 字节内存，要求 x0 为零、x8 为 `0x02000800`。逐例对照 RV64I 的全部寄存器、全部内存和退出码，包含保存旧值后修改指针的情况。
- [matrix](../test/targets.py) 取三个同平台编译器作为第一代。每个编译全部三份工程请求，得到九个编译器，对角线为第二代。然后九个编译器各编译三份请求，每次核对完整镜像。例如在 Windows 上运行生成 Linux x64 代码的编译器，输入 RV64I 工程，结果应与 Linux x64 上运行的 RV64I 交叉编译器逐字节相同。共 27 次比较，对角线再次自编得到第三代。随后用三个运行在 Linux x64 上的编译器跑[机器状态套件](../test/compatibility.py)，检查三端的诊断和完整状态。

Linux x64 在宿主内核上运行。默认 Windows 测试用 [Unicorn](../test/x64/windows.py) 执行实际指令、重定位镜像并模拟六个系统函数。它不能验证 Windows 加载器与真实系统调用。已有 Wine 的环境还可以运行 `WINE=wine64 make matrix`。仅运行自己信任的源码生成的程序。

# Verto x86-64 共享后端

这里保存 Windows 和 Linux 共同使用的 16 个 v2 模块。每个系统在自己的 `src/Modules` 清单中选择运行时、指令、入口和镜像格式。两个目标都沿用 r6 的 11 个 Runtime 模块。

| 要查的概念 | 入口 |
|---|---|
| 寄存器编号和 ModR/M、REX、SIB | [Registers](src/Target/ISA/X64/Registers.vt) 和 [Memory](src/Target/ISA/X64/Memory.vt) |
| 选择编码、计算分支距离和标签位置 | [Instruction](src/Target/ISA/X64/Instruction.vt) 和 [Assembly](src/Target/ISA/X64/Assembly.vt) |
| 运行时角色和物理存储位置 | [Homes](src/Target/ABI/Homes.vt) |
| 运行时调用、返回和间接分派 | [Control](src/Target/Stream/Control.vt) 和 [Dispatch](src/Target/ABI/Dispatch.vt) |
| Cell 更新、局部位置与用户代码布局 | [Changes](src/Target/Stream/Changes.vt)、[Moves](src/Target/Stream/Moves.vt) 和 [Addresses](src/Target/Stream/Addresses.vt) |
| 状态程序的指针、访问宽度和并行写入 | [Selection](src/Target/State/Selection.vt)、[Guards](src/Target/State/Guards.vt) 和 [Values](src/Target/State/Values.vt) |

## 模块归属

从目标目录调用 [publish.sh](tools/publish.sh)。`r6/` 开头的逻辑路径来自 `../compiler-r6/src`。其余路径由目标目录的 `src` 或本目录的 `src` 提供。同名冲突会中止构建。逻辑路径保持稳定，因此移动共享模块不会改变发布源码里的来源标记。

脚本按清单原序写出文件键、NUL、文件原始字节、NUL。合成外部名称行和源码单元的是 [Publish.vt](../compiler-r6/tools/Publish.vt)。[cross.mk](tools/cross.mk) 负责用 r6 创建交叉编译器。各目标另有原生重建入口。

## 寄存器和系统边界

语言内部使用同一份约定。R14 是字节流代码基址，R15 是数据基址。RBP 下方 128 字节容纳分派表，上方 128 字节容纳溢出位置和保留项。R12 是语言栈顶。Win64 原生帧和 Linux 进程入口帧分别为这两块内存预留空间。操作系统调用的参数位置、易失寄存器保存和错误处理由各自的系统适配器决定。

在系统目标目录执行 `make check-modules`，可用 [r6 的模块分析](../compiler-r6/tools/modules.py) 核查名称、依赖和发布内容。例如 `grep -w RunStream build/locations.tsv` 可同时定位规则在模块和合成源码中的行号。`build/dependencies.json` 记录逻辑模块、原清单键和各个名称的引用。修改后可使用 `python3 -B ../compiler-x64/tests/organization.py --source build/native/Verto.vt` 检查新发布的源码。

[共享测试](tests/suite.py) 接收目标提供的执行方法、映像检查器和原生重建方法，用同一套数据检查字节流程序和状态程序。[变体测试](tests/variants.py) 临时改变堆上限、栈上界、Core 连接规则和运行时启动规则，验证这些代码实际参与了程序的生成或执行。

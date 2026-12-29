# 重建与验收

在 `compiler-linux-x64` 目录执行。普通使用见[首页](../README.md)。程序从文件或二进制管道读取输入。源码包解压后保留相邻目录即可离线重建。

## 两条自举路径

1. `make native` 从 `release/verto` 编译发布器，由发布器把 95 个模块合成单文件，再原生编译三代。输出在 `build/native`。
2. `make bootstrap` 以 r6 的 `release/Verto.elf` 为起点。GCC 只编译 [RV64I 运行器](../../compiler-r6/tools/Guest.c)。用运行器执行 r6 发布器和编译器，得到 `build/LinuxX64.elf`。它在 RV64I 上运行，输出 Linux x86-64 ELF。用它编译同一份源码获得 G1，然后在 x86-64 内核上运行 G1、G2、G3，分别生成 G2、G3、direct。

[共享测试](../../compiler-x64/tests/suite.py) 重新用 G3 走原生发布路径，比较两份合成源码和每代输出，并核对 Runtime 模块集合、各目录归属和清单唯一性。`make check-release` 还须匹配 `release/SHA256SUMS` 中的三个发行文件。只需验证即用包时，运行 `./verify.sh`。

## 正确性与失败路径

```sh
make check-release
make check-kernel
```

独立验收需要 x86-64 Linux、GNU Make、GCC、Python 3.10+ 和常用命令行工具。第二条命令另需支持系统调用注入的 strace 和本机跟踪权限。输出均写入 `build/`。

| 报告 | 验收依据 |
|---|---|
| `inventory.json` | [模块检查器](../../compiler-x64/tests/organization.py) 调用 r6 的名称和依赖分析，逐行比对发布源码及外部名称。`locations.tsv` 列出每个名称在模块和发行源码中的行号，`dependencies.json` 和 `dependencies.dot` 记录引用关系 |
| `report.json` | 交叉与原生编译结果逐字节一致。[ELF 检查器](../tests/elf.py) 独立解读程序头、段权限、动态表、节地址、入口和长度。运行结果与 r6 和测试期望比较。每个[状态用例](../../compiler-x64/tests/differential.py)都比较 32 个字、4 KiB 内存及退出状态 |
| `portability.json` | [变体测试](../../compiler-x64/tests/variants.py) 验证在 x64 上重建 RV64I 编译器，改变堆上限和栈界，分别更改 Core 和运行时入口，检查对应行为是否发生变化 |
| `kernel.json` | [系统测试](../tests/kernel.py) 使用分段管道、关闭的描述符、`/dev/full`、断开的管道和进程地址空间上限。启用跟踪时同时检验 EINTR、部分写入、异常长度、系统调用失败、内存扩容和最终编译结果 |
| `matrix.json` | [多平台互编](../tests/matrix.py) 记录宿主、目标、输入源码所描述的后端与输出摘要 |

运行 `python3 -B tests/kernel.py --require-move` 可以额外要求自编译时内核实际移动过映射。能否原地扩容由内核当时的地址布局决定。随机回归可以在完成 `make bootstrap` 后指定不同的 `--seed` 和 `--rounds`，例如 `python3 -B tests/verify.py --seed 73193 --rounds 8 --report build/extra.json`。

## 在 Linux x86-64 上生成其他平台的程序

```sh
make targets
build/targets/verto-windows-x64 < examples/SwapBytes.vt > build/swap.exe
build/targets/verto-linux-rv64 < examples/SwapBytes.vt > build/swap.rv64
```

这两个编译器都由 Linux 原生编译器从另一个后端的单文件源码生成。[构建脚本](../tools/targets.sh) 让每个交叉编译器再编译对应源码，要求与该目标的发行编译器完全相同。此步骤不需要运行目标系统。可将 `swap.exe` 复制到 Windows 或在 Wine 下运行。运行 RV64I 用例可先执行 `make build/guest`，再执行 `printf AB | build/guest build/swap.rv64`。标准输出应为 `BA`。

## 互编矩阵

`make check-matrix` 只选两个 Linux 平台。`make check-windows` 再加入 Windows 发行文件，使用 Wine 运行 PE。可通过环境变量 `WINE` 指定 Wine 可执行文件路径。RV64I 程序由 r6 运行器执行。

对每个宿主 H 和目标 T，先用 H 的本机编译器编译 T 的编译器源码，得到在 H 上输出 T 格式的编译器。再把各个后端 S 的源码交给它，结果必须与在 T 上构建的、面向 S 的编译器完全一致。三平台共有 9 个编译器和 27 次比较。例如在 Windows 上运行面向 Linux x86-64 的编译器并输入 RV64I 后端源码，输出应等于 Linux x86-64 上构建的 RV64I 交叉编译器。

## 发布文件

`make dist` 从已核对摘要的发行文件创建两个 tar.gz。即用包包含可执行文件、单文件源码、示例、验证脚本和状态转换工具。源码包另含模块、共享依赖、r6 种子、测试与可选的 Windows 发行文件。打包时固定归档顺序、权限与时间。`make dist-cross` 另建一个可在 Linux x86-64 上同时生成三个平台程序的即用包。解压后在各包根目录运行 `sha256sum -c SHA256SUMS` 可检查内容。

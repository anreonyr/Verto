# Linux x86-64 编译器

[verto](release/verto) 在 x86-64 Linux 上从标准输入读取 Verto 源码，将可直接运行的 ELF64 写到标准输出。编译器自身、运行时、指令选择和 ELF 写入均使用 Verto v2。生成的文件是静态位置无关可执行文件，运行时只需要 Linux 内核。

## 运行示例

在本目录执行以下命令。若使用即用包，请参阅[即用包说明](docs/Quickstart.md)。

```sh
./verify.sh
mkdir -p build
release/verto < examples/SwapBytes.vt > build/swap && chmod +x build/swap
printf AB | build/swap
```

输出为 `BA`。[SwapBytes.vt](examples/SwapBytes.vt) 第一行是空的外部名称表，第二行是 `Main [a, b] => [b, a]`。请保留第一行，输入时不要多加换行。生成新文件后需要赋予执行权限。

[verify.sh](verify.sh) 从[单文件源码](release/Verto.vt) 重建两代编译器，比较完整二进制，验证字节交换和输入不匹配的退出状态，再逐字节比较[寄存器交换](examples/SwapRegisters.vt)后的全部状态。检查只需 POSIX shell 和基本命令。另有可选的 JSON 查看工具。

```sh
python3 -B tools/state.py build/verify/SwapRegisters examples/state.json
```

## 修改和重建

修改 [src/Modules](src/Modules) 列出的模块。从本目录运行 `make` 或 `sh tools/rebuild.sh`。脚本先用发行编译器将 [Publish.vt](../compiler-r6/tools/Publish.vt) 编译为原生发布器，再按清单传入源码。发布器合成 `build/native/Verto.vt`，种子和后续每一代编译器均使用同一份源码。日常构建比较 G2 和 G3，保留原发行文件。还原发行版时可额外比较种子和每一代。

```sh
sh tools/rebuild.sh release/verto build/native --check
cmp release/Verto.vt build/native/Verto.vt
```

[架构说明](docs/Architecture.md) 介绍 71 个 r6 模块、16 个[共享 x64 模块](../compiler-x64/README.md)和本目录 8 个模块之间的边界。Linux 专有的内容集中在进程与内存服务、字节和状态传输、系统调用以及 ELF 布局。

## 独立验证

| 在本目录执行 | 做什么 |
|---|---|
| `make targets` | 在 Linux x86-64 原生构建输出 Linux RV64I 与 Windows x86-64 程序的两个编译器，并核对目标发行文件 |
| `make cross` | 从 r6 的 RV64I 种子构建能输出 x86-64 ELF 的 RV64I 编译器 |
| `make bootstrap` | 用交叉编译器创建 G1，再由 Linux 内核直接执行三次编译并比较每代 |
| `make verify` | 验证自举、字节流、状态、诊断、ELF 和 Linux 错误处理 |
| `make check-modules` | 检查 v2 模块、名称归属、Runtime 依赖与合成源码，生成名称和依赖索引 |
| `make check-release` | 完整回归，比较发行文件及配额、栈、Core 和 Runtime 的变体 |
| `make check-kernel` | 用 strace 检查短写、中断、失败和自举时的内存扩容 |
| `make check-matrix` | 运行 Linux x86-64 与 Linux RV64I 的 4 个编译器，核对 8 个结果 |
| `make check-windows` | 加入 Windows x86-64，在 Wine 下运行 PE，核对 9 个编译器的 27 个结果 |
| `make dist` | 在 `build/dist` 创建即用包和含测试依赖的源码包 |
| `make dist-cross` | 在 Linux x86-64 上构建并打包[三个目标的编译器](docs/Targets.md) |

基础自举只需要本目录和相邻的共享源码。独立验收使用 GNU Make、GCC、Python 3.10+ 和相邻的 r6 种子及测试。详见[验证说明](docs/Verification.md)。

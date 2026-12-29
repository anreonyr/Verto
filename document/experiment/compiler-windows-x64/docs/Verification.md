# Windows x64 验收与复现

本目录保留可重跑的验证程序。验证用的源码、初值和预期值不会进入编译器或它生成的程序。Windows 可执行文件在 x86-64 Linux 上用 Wine 10 运行。另用 Windows 版 CPython 3.12 在 Wine 下检查主机脚本。原生 Windows 硬件和微软内核仍待复验。

## 自举和主机互换

在 Windows 命令提示符中运行 `verify.cmd`，从发行单文件自编两次。脚本先比较文件大小，再将每对文件按二进制拼接，交给 [CheckPair.vt](../examples/CheckPair.vt) 逐字节比较。还要验证故意不相等的输入返回 1 且无输出。在源码目录可继续运行 `py -3 tools\rebuild.py --check`，从清单和模块完成独立发布与自举。

在 Linux 上运行以下命令。可通过 `WINE` 指定 Wine 可执行文件。

```sh
sha256sum -c release/SHA256SUMS
make check-release
make check-services
```

`make check-modules` 检查 v2 模块的名称归属、依赖和发布内容，生成 `build/locations.tsv` 和 `build/dependencies.json`。

`make check-release` 包含模块检查，并以相邻的 r6 发行编译器生成 RV64I/Linux 主机的 Windows 交叉编译器。它生成 G1，随后 G1、G2、G3 依次读取相同的源码。四次 PE 输出必须相同。[共享验收程序](../../compiler-x64/tests/suite.py) 再从 Windows 端发布全部模块，比较源码、各代映像和发行文件，结果写入 `build/report.json`。

[portability.py](../tests/portability.py) 让 Windows 程序重新构建两份 RV64I/Linux 映像。随后逐次改变纯 v2 源码中的一处约束，检查堆、栈、Core 与运行时入口。单页堆能容纳 128 个节点，再多一个必须失败。降低栈上界后，短输入仍能反转，较深的非尾递归应明确失败。破坏 Core 的 Join 应同时阻止两条路径。把共享运行时入口指向失败分支只应影响流程序。记录在 `build/portability.json`。

## 输出与状态

- [pe.py](../tests/pe.py) 只用标准库读取 PE 头、节表、导入表、重定位与展开记录，逐项对照入口真实指令，检查文件长度、补齐字节和权限。
- [streams.py](../../compiler-x64/tests/streams.py) 同时执行 Windows 和 r6 程序，对照退出码、完整输出与已有预期。完整模式包含全部 256 个字节、1 MiB 输入、文件与管道、多文件工程、输出后缀失败、530 个非字节名称、1,038 组树、1,060 个迷宫、显式 v1 和默认 v2 用例。
- [differential.py](../../compiler-x64/tests/differential.py) 把相同的初值交给两个目标。逐次比较全部 32 个逻辑寄存器、4 KiB 内存和退出码，包括失败状态。复用原有的机器用例、随机状态和混合写入生成器。诊断测试比较完整诊断文本，普通编译拒绝必须无输出。默认全量种子为 20261229，共 32 轮。可在自举后用 `python3 -B tests/verify.py --full --check-release --seed 73193 --rounds 32` 更换种子。

## 可控的系统调用

`make check-services` 需要额外安装 `unicorn==2.1.4`。[services.py](../tests/services.py) 把生成的代码放到不同于首选基址的地址，按目录应用 DIR64 重定位，并以可控返回值提供六项系统调用。其余指令来自生成的 PE。测试在调用时检查栈对齐与第五个参数，覆盖所有易失整数寄存器和影子空间，验证短读写、EOF、无进展写入、异常计数、拒绝提交和扩容。另记录三种状态程序的实际内存访问顺序。25 项结果写入 `build/services.json`。这组检查与 Wine 下直接执行真实程序的回归相互独立。

## 打包

运行 `python3 -B tools/package.py` 在 `build/dist` 创建即用包和源码包。两个 ZIP 都带文件级 SHA-256 清单。源码包仅带重建和测试 Windows 目标所用的 r6 输入，保持原有目录相对位置。解压后请先进入 `compiler-windows-x64`。

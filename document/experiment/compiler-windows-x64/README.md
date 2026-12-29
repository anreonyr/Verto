# Windows x86-64 编译器

[发行编译器](release/Verto.exe) 从标准输入读取 Verto 源码，直接输出 AMD64 的 PE32+ 控制台程序。编译器自身、运行时、x64 指令生成和 PE 写入都使用 Verto v2。前端、Core、机器状态语义和全部 11 个 Runtime 模块直接引用相邻目录的 r6 源码。

## 在 Windows 上使用

在本目录的 **cmd.exe** 中运行下列命令。二进制文件请用文件重定向，避免终端的换行或编码转换。

```bat
verify.cmd
release\Verto.exe < examples\SwapBytes.vt > SwapBytes.exe
SwapBytes.exe < examples\AB.bin > result.bin
fc.exe /b result.bin examples\BA.bin
```

[SwapBytes.vt](examples/SwapBytes.vt) 匹配两个字节并交换它们。第一行是外部名称行，此例为空。文件必须保留这一行。[verify.cmd](verify.cmd) 从[单文件源码](release/Verto.vt) 重建两代编译器，用 Verto 程序比较完整二进制，并验证正确输出和失败时的空输出。生成的文件保存在 `build\windows`。编译不需要第三方运行库、汇编器或链接器。

状态程序也生成 EXE。可选的 Python 标准库工具将 JSON 转成二进制状态，并显示执行结果。

```bat
release\Verto.exe < examples\SwapRegisters.vt > SwapRegisters.exe
py -3 tools\state.py SwapRegisters.exe examples\state.json
```

预期 x5 和 x6 互换，x7 与内存保持原值。见[状态格式、退出码与限制](docs/Architecture.md)。

## 修改模块并自举

按 [src/Modules](src/Modules) 的顺序发布 96 个模块。带 `r6/` 的 71 个模块从 `../compiler-r6/src` 读取，[共享 x64 目录](../compiler-x64/src/) 提供 16 个，本目录提供 9 个 Windows 模块。编辑模块后执行以下命令。需要 Python 3.10 或更高版本和旁边的 r6 和 x64 共享源文件。

```bat
py -3 tools\rebuild.py
```

Windows 编译器先把 [Publish.vt](../compiler-r6/tools/Publish.vt) 编译成发布器，再由发布器生成单文件源码。Python 只传送清单和文件内容。输出在 `build\native`。普通重建要求 G2 和 G3 相同，另加 `--check` 要求种子、G1、G2、G3 全部一致。发布文件不会被覆盖。

## 从 r6 重建并验证

在 64 位小端 Linux 上安装 GCC、GNU Make、Python 3.10+ 和 Wine 64 位运行环境。可用 `WINE` 指定启动程序的路径。以下命令分别用于独立构建或验证。

| 命令 | 结果 |
|---|---|
| `make cross` | 以原版 r6 为种子，生成运行在 RV64I/Linux、输出 PE 的 `build/Windows.elf`，不需要 Wine |
| `make bootstrap` | 生成 Windows G1，运行 G1、G2、G3 并逐代比较结果 |
| `make verify` | 完成自举、Windows 模块重建、PE 结构检查和常规差分回归 |
| `make check-release` | 扩大差分回归，核对三个发行文件，双向构建并执行资源上限和源码变体测试 |
| `make check-services` | 用可选依赖 `unicorn==2.1.4` 独立检查重定位、Win64 调用、读写失败与内存顺序 |

只需要交叉编译某个示例时，在 `make cross` 后执行以下命令。

```sh
build/guest build/Windows.elf < examples/SwapBytes.vt > build/SwapBytes.exe
printf AB | wine build/SwapBytes.exe
```

[实现说明](docs/Architecture.md) 介绍主机与目标的选择、两条编译路径和 ABI。[验收说明](docs/Verification.md) 列出检查方法、实测范围和限制。本次执行环境为 Linux 上的 Wine 10，原生 Windows 仍待复验。发行 EXE 未签名。

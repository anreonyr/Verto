## Linux x86-64 多目标包

包内的三个编译器都在 Linux x86-64 上直接运行。按输出程序的目标平台选择命令。

| 命令 | 输出 |
|---|---|
| `./verto` | Linux x86-64 静态 PIE |
| `./verto-windows-x64` | Windows x86-64 PE32+ 控制台程序 |
| `./verto-linux-rv64` | Linux RV64I ELF |

```sh
./verto-windows-x64 < examples/SwapBytes.vt > swap.exe
./verto-linux-rv64 < examples/SwapBytes.vt > swap.rv64
```

可以在 Windows 的 cmd.exe 中运行 `swap.exe < examples\AB.bin`，也可在 Linux 上通过 `wine swap.exe < examples/AB.bin` 测试。RV64I 产物可交给源码包中的 r6 运行器。两例的预期输出均为 `BA`。

这个包里的 `Verto.vt` 描述 Linux x86-64 后端。要重建交叉编译器，在源码包的 `compiler-linux-x64` 中运行 `make targets`。构建时会分别用交叉编译器重建对应系统的发行编译器，逐字节核对结果。`./verify.sh` 检查本机目标，`sha256sum -c SHA256SUMS` 检查包内的全部文件。

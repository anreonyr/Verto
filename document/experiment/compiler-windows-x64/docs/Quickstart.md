# Verto for Windows x86-64

在解压目录打开 **命令提示符（cmd.exe）**，运行 `verify.cmd`。它会从 `Verto.vt` 重建两代编译器，逐字节比较三个 EXE，编译示例并验证成功与失败两条路径。结果写入 `build\windows`。看到 `PASS` 即完成。

编译器和它生成的程序只导入 Windows 自带的 KERNEL32.dll。编译普通程序不需要 Python、C 编译器或汇编器。EXE 未签名。发布前在 Linux 上通过 Wine 10 运行，尚未在原生 Windows 主机上复验。

## 编译一个字节流程序

```bat
Verto.exe < examples\SwapBytes.vt > SwapBytes.exe
SwapBytes.exe < examples\AB.bin > result.bin
fc.exe /b result.bin examples\BA.bin
```

预期输出文件正好有两个字节 `BA`。示例的第一行为空，第二行是 `Main [a, b] => [b, a]`。第一行留给外部名称，保存源码时请保留它。请使用不带 BOM 的源码文件。二进制重定向请用 cmd.exe，在 PowerShell 也可以运行 `cmd.exe /d /c "Verto.exe < examples\SwapBytes.vt > SwapBytes.exe"`。

`Verto.exe` 从标准输入接收完整源码，将生成的 PE32+ 文件写到标准输出。编译成功返回 0。编译失败返回 1，输出为空。请先检查退出码，再使用发生重定向后生成的文件。用 `echo AB` 会额外送入换行，触发这个示例的长度检查。

## 运行状态程序

```bat
Verto.exe < examples\SwapRegisters.vt > SwapRegisters.exe
py -3 tools\state.py SwapRegisters.exe examples\state.json
```

第二条命令使用 Python 3 标准库显示寄存器和选定的内存区间。x5 变为 `0xfedcba9876543210`，x6 变为 `0x0123456789abcdef`，x7 和内存保持原值。x11 是本次并行交换使用的临时位置。

状态程序本身接受和返回 4,352 字节。前 256 字节为小端序的 32 个 64 位逻辑寄存器，随后为 4 KiB 内存。x0 必须为零，x8 必须为 `0x02000800`。内存窗口从 `0x02000000` 开始。完整状态写回后，进程退出码与 x10 一致。状态 2 表示动态写冲突，3 表示动态地址错误。格式错误返回 1，输出为空。

## 从单文件自举

```bat
Verto.exe < Verto.vt > Next.exe
fc.exe /b Verto.exe Next.exe
```

`Verto.vt` 是由模块清单生成的纯 v2 源码。修改模块并重建发行版时请使用对应的源码包。随包的 `SHA256SUMS` 按相对路径列出各文件校验值。

# Verto for Linux x86-64

在解压目录运行 `./verify.sh`。脚本会从单文件源码重建两代编译器，比较全部字节，并运行字节流程序和状态程序。结果写入 `build/verify`。如果复制文件时丢了权限，请先执行 `chmod +x verto verify.sh`。

## 编译并运行

```sh
./verto < examples/SwapBytes.vt > swap && chmod +x swap
printf AB | ./swap
```

预期输出为两个字节 `BA`。第一行是留给外部名称的空行，第二行为 `Main [a, b] => [b, a]`。保留源码的第一行。示例要求输入恰好为两个字节，用 `echo` 会多送一个换行。

`verto` 从标准输入读取 Verto 源码，将静态位置无关的 ELF64 写入标准输出。成功返回 0，编译失败返回 1 且输出为空。编译器和生成的程序可以直接由 Linux 内核加载，不依赖动态链接器、libc、汇编器或模拟器。

## 自举

```sh
./verto < Verto.vt > next && chmod +x next
cmp verto next
```

两个文件应逐字节一致。包中的 `Verto.vt` 由模块清单生成，日常修改请使用源码包。

## 执行状态程序

```sh
./verto < examples/SwapRegisters.vt > registers && chmod +x registers
./registers < examples/input.state > output.state
cmp examples/expected.state output.state
```

如需查看寄存器和内存，可以选用 Python 标准库工具。

```sh
python3 tools/state.py ./registers examples/state.json
```

x5 变为 `0xfedcba9876543210`，x6 变为 `0x0123456789abcdef`，x7 和内存保持原值。x11 是本次交换使用的临时位置。

每个状态包必须恰好为 4,352 字节。先按小端序放置 32 个 64 位逻辑寄存器，再放置从逻辑地址 `0x02000000` 开始的 4 KiB 内存。x0 必须为零，x8 必须为 `0x02000800`。管道写入方发送完数据后需要关闭写端。状态 2 表示动态写入冲突，3 表示动态地址错误，二者仍返回完整状态包。

可用 `sha256sum -c SHA256SUMS` 检查随包文件。

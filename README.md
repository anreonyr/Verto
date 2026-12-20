# Verto

Verto is a self-hosting language built around pattern rewriting. Its compiler emits RV64I machine code and writes its own Linux ELF executable.

Verto 用 `Pattern => Pattern` 描述变换。比如，下面这条规则把一对值交换位置。

```text
swap = Pair(a, b) => Pair(b, a) .
```

编译器也由这样的规则组成。它从标准输入读取自身源码，依次完成解析、特化、指令选择、布局与重定位，再将完整的可执行文件写入标准输出。

目前支持编译器自举所需的语言子集。上面的规则展示绑定与构造语法，单独一条规则还不能作为可执行程序的入口。

## 复现自举

在小端 Linux 环境准备 C11 编译器、Linux ELF 头文件、GNU Make、shell 和 GNU coreutils，在仓库根目录运行

```sh
make native
```

这会用 [Verto 种子](seed/verto.elf) 和 [RV64I 执行器](tests/run.c) 连续编译三代。每一代只读取相同的源码，`cmp` 分别比较指令区与完整 ELF。无需 Python 或外部汇编器。

也可以直接观察两代之间的数据流。

```sh
make build/run build/self.pat
build/run seed/verto.elf <build/self.pat >build/first.elf
build/run build/first.elf <build/self.pat >build/second.elf
cmp build/first.elf build/second.elf
```

当前基线包含 558 条声明，生成 51,705 条 RV64I 指令。三代完整 ELF 均为 535,207 字节，逐字节一致。[V0 验证](document/verification/v0.log)在仓库执行器和 QEMU 10.0.13 上分别从种子开始，每一代的两个执行结果也完全相同。尚未在 RISC-V 真机上复核。

## 阅读源码

| 目录 | 建议起点 |
|---|---|
| [source](source) | 从 [语法](source/syntax.pat) 和 [前端](source/compiler.pat) 读到 [自举入口](source/build.pat) |
| [target/riscv64](target/riscv64) | 跟踪 [指令选择](target/riscv64/select.pat)、[编码](target/riscv64/encode.pat) 和 [ELF 输出](target/riscv64/linux.pat) |
| [seed](seed) | 查看初始编译器与从上一阶段重建它所需的材料 |
| [tests](tests) | 查看连续自编译、修改规则后再自编译和错误输入检查 |
| [document](document) | 阅读 [语言模型](document/language.md)、[自举实现](document/bootstrap.md) 与 [验证记录](document/verification/test.log) |

`make test` 用 Python 3 重建初始种子并执行回归测试。`make llvm` 使用 libLLVM-19 独立核对指令编码。安装 qemu-riscv64 后，`make qemu` 可独立运行三代，`make v0` 会检查固定基线并逐代交叉比较两个执行器的结果。

## 语言原语

[V1 逐项审查](document/intrinsics.md) 从 27 条 `intrinsic` 和 1,001 个实际调用点出发，区分模式能表达的行为、V0 的值布局以及外部读写。运行 `make v1` 可复现逐条删除、三组缩减自举和逐位运算对照。最大实验使用 2²⁷ 个 Cell。缩减仅发生在测试副本中，仓库种子和编译器源码保持 V0 基线。

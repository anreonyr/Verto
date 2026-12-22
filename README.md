# Verto

Verto is a self-hosting language built around pattern rewriting. Its compiler emits RV64I machine code and writes its own Linux ELF executable.

## .vt 语言与编译器

[vt/](vt/README.md) 包含使用原生语法的 Core、布局编译器和 RV64I 工具。两种入口先按模式确定范围，再用 `#v` 约束共同的 Form。例如 `Inspect #v a :: #v #v => (v,a)` 中，`v` 是有序叶子组成的串，`a` 保留中间实参的分组和位置。布局入口以显式更新 `s{...}` 指定写回目标。

| 在仓库根目录运行 | 检查内容 |
|---|---|
| `make selfhost` | 用 `vt/seed/core.elf` 自举，逐字节比较种子和三代 ELF |
| `make smoke` | 构建 .vt 工具和示例，检查读写行为和机器码摘要 |
| `make verify` | 运行完整回归和第三代重建，依赖见 [vt/README.md](vt/README.md) |
| `make clean-vt` | 清理 .vt 构建产物，保留种子 |
| `make native` | 用 `seed/verto.elf` 复现下文的 .pat 自举 |

两个编译器分别使用各自的输入语法、种子和构建目录。下文保留原始自举版本的说明。

## .pat 自举版本

Verto 用 `Pattern => Pattern` 描述变换。比如，下面这条规则把一对值交换位置。

```text
swap = Pair(a, b) => Pair(b, a) .
```

编译器也由这样的规则组成。它从标准输入读取自身源码，依次完成解析、特化、指令选择、布局与重定位，再将完整的可执行文件写入标准输出。

目前支持编译器自举所需的语言子集。上面的规则展示绑定与构造语法，单独一条规则还不能作为可执行程序的入口。

### 复现自举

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

当前基线包含 558 条声明，生成 51,705 条 RV64I 指令。三代完整 ELF 均为 535,207 字节，逐字节一致。以上结果在随仓库提供的执行器上验证，尚未在 QEMU 或 RISC-V 真机上复核。

### 阅读源码

| 目录 | 建议起点 |
|---|---|
| [source](source) | 从 [语法](source/syntax.pat) 和 [前端](source/compiler.pat) 读到 [自举入口](source/build.pat) |
| [target/riscv64](target/riscv64) | 跟踪 [指令选择](target/riscv64/select.pat)、[编码](target/riscv64/encode.pat) 和 [ELF 输出](target/riscv64/linux.pat) |
| [seed](seed) | 查看初始编译器与从上一阶段重建它所需的材料 |
| [tests](tests) | 查看连续自编译、修改规则后再自编译和错误输入检查 |
| [document](document) | 阅读 [语言模型](document/language.md)、[自举实现](document/bootstrap.md) 与 [验证记录](document/verification/test.log) |

`make test` 用 Python 3 重建初始种子并执行回归测试。`make llvm` 使用 libLLVM-19 独立核对指令编码。安装 qemu-riscv64 后可用 `make qemu` 复核三代自举。

# Verto

Verto 用模式描述要观察的结构，用替换规则构造结果。编译器用 Verto 编写，生成 RV64I Linux ELF。编译器和示例都由同一个 [Build.vt](Build.vt) 构建。

## 运行两个程序

需要小端 64 位 Linux、GCC、GNU Make、常用 GNU 命令行工具和可用的 `/proc/self/fd`。测试另需 Python 3 和标准库。仓库包含 RV64I 执行器和一份自举种子，可以离线构建。

```sh
make -j2
printf abcd | build/run build/Reverse.elf
printf AAB  | build/run build/Position.elf
```

标准输出分别为 `dcba` 和 `BA`，执行统计写到标准错误。

[Reverse](Examples/Reverse/Main.vt) 只有一条规则。

```verto
Run xs => Flip xs
```

它的 [Project.vt](Examples/Reverse/Project.vt) 把 [Sequence](Sequence/Tree.vt) 的 `Reverse` 绑定为本地的 `Flip`。编译器也直接使用 `Sequence`。[Position](Examples/Position/Main.vt) 没有依赖，它要求前两个字节相同，再用第三个字节替换第一个位置。给它 `ACB` 会匹配失败，不产生输出。

## 从哪里读起

| 想了解什么 | 入口 |
|---|---|
| 构建哪个目标、从哪条规则开始 | [Build.vt](Build.vt) |
| 编译器包含哪些文件、直接使用哪些规则 | [Compiler/Project.vt](Compiler/Project.vt) |
| 如何从规则得到机器码 | [Compiler/Main.vt](Compiler/Main.vt) 中的 `Build`、[Core/Rewrite.vt](Compiler/Core/Rewrite.vt) 和 [Target/Build.vt](Compiler/Target/Build.vt) |
| 一条规则怎样匹配、绑定和替换 | [语言与实例](document/Language.md) |
| 工程如何组合、依赖如何替换 | [工程与自举](document/Project.md) |
| 何时观察旧内容、何时保留地址 | [机器状态](document/Platform.md) |
| 未完成的替换如何共享和回收 | [运行时](document/Runtime.md) |

`Core` 是编译器内部的一组规则。名称表、位串编码和 Cell 的实现也留在编译器内。独立工程 [Sequence](Sequence/Project.vt) 提供串操作、选择和比较，使用者显式导入所需的名称。没有隐式加载的标准库。

## 构建与验证

| 命令 | 结果 |
|---|---|
| `make build/Verto.elf` | 用 [种子](tool/seed.elf) 构建编译器 |
| `make build/Reverse.elf` | 用构建出的编译器生成一个目标 |
| `make test` | 运行示例、语言、工程、机器状态、排布、堆和服务回归 |
| `make heap` | 检查跨回收共享、扩容、槽复用和耗尽失败 |
| `make selfhost` | 重新构建三代，逐字节比较镜像和输入记录 |
| `make reproduce` | 在空目录中用独立的请求驱动复现编译器并编译一个交换程序 |
| `make -j2 verify` | 全量验证，另要求第三代与仓库种子一致 |
| `make clean` | 删除本地的 `build/` |

正常构建会核对上次实际读取的输入和工具，再决定能否复用结果。修改编译器后可以先用 `make selfhost` 检查新镜像是否稳定。若镜像改变，核对变更后以稳定的第三代更新 `tool/seed.elf`，再执行完整验证。

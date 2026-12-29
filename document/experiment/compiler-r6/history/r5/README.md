# Verto v2 · RV64I 离线发行版

直接把源码交给 [release/Verto.elf](release/Verto.elf)，标准输出就是 RV64I ELF。编译器、指令选择、寄存器分配和 ELF 编码都在 [release/Verto.vt](release/Verto.vt) 中。编译路径只需一个 RV64I 执行器。本包提供两个执行入口，分别用于字节流和带初始寄存器、内存的机器程序。

## 先运行自己的程序

在 64 位小端 Linux 上解压，进入 `Verto-v2`。准备 GCC、Make 和常用命令行工具。下面所有命令均从解压目录执行。第一行空行是外部名称表，必须保留。

```sh
set -eu
make guest
mkdir -p build
printf '\nMain [x, y] => [y, x]\n' > build/First.vt
./guest release/Verto.elf < build/First.vt > build/First.elf
printf AB | ./guest build/First.elf
printf '\n'
```

输出为 `BA`。执行器把 JSON 统计写到标准错误。用 `&&` 或 `set -e` 确保编译成功后才运行产物。换成下面两条命令即可运行模板版广度优先搜索，结果为 `RRDDRRUURRDDRRUURR`。

```sh
./guest release/Verto.elf < targets/Maze.vt > build/Maze.elf
./guest build/Maze.elf < targets/maze.txt
printf '\n'
```

## 观察真实机器状态

状态执行器只依赖 Python 3.10 以上版本的标准库。它从 ELF 入口逐条解码，允许设置全部通用寄存器和规定窗口内的内存。编译仍用相同命令。

```sh
./guest release/Verto.elf < targets/Swap.vt > build/Swap.elf
python3 tools/rvstate.py build/Swap.elf examples/state.json --trace
./guest release/Verto.elf < examples/Pointer.vt > build/Pointer.elf
python3 tools/rvstate.py build/Pointer.elf examples/pointers.json --trace
```

第一份程序把 x5 与 x6 交换，x7 保持 `0x5555aaaacccc3333`。第二份先改写 x9，随后经原地址和新地址读取两个 64 位字。x5 应为 `0x7766554433221100`，x6 应为 `0xffeeddccbbaa9988`。修改 JSON 后可以直接重新执行同一个 ELF。

- [语言与兼容入口](docs/Language.md) 涵盖单树、作用域、模板、联合替换、投影和 `//%v1`。
- [机器约定](docs/Platform.md) 说明如何定义位置映射、访问宽度、权限、快照、动态比较、错误与边界。
- [Swap 全链路](docs/Swap.md) 把一条替换规则与真实地址、指令字及寄存器变化逐一对应。
- [改动和取舍](docs/Changes.md) 记录保持的部分、分阶段引导原因以及使用限制。
- [构建和验收记录](docs/Verification.md) 列出逐代指标、命令和证据索引。

## 从原始种子重建

```sh
sha256sum --quiet -c DELIVERY.sha256
sh release/rebuild.sh
```

脚本仅用 shell、GCC 和随包资料，从原始 v15 开始。它会打印新目录及 `g3.elf` 路径，核对历史产物和三代结果，并让每一代编译执行模板版迷宫。重建无需下载、Python、Node.js 或额外的 Verto 工具。

## 一键复验

```sh
sh verify.sh
```

完整检查需要 Python 3.10+、GNU patch、GCC、Node.js 24 及常用 Linux 工具。无需 npm 或 pip 依赖。它会创建新的 `build/verify-*` 目录，将命令、用时、退出状态和原始日志写入其中的 `logs/`。若只缺 Node.js，`sh verify.sh --core-only` 可跳过原封存 v15 的 Node.js 回放，其余发行版检查照常执行。`sh verify.sh --replay logs/final/summary.json` 只复用发布时的随机种子。

原始任务书、提案、历史说明与旧证据保留在 `TASK.md`、`Proposal.txt`、`START.md`、`evidence/` 等处。`START.md` 和 `try.sh` 描述 r3 交接起点。请使用上面的 `release/` 命令运行 v2。`logs/final/` 存放本次交付的实测结果。`logs/` 第一层和 [PROGRESS.md](PROGRESS.md) 保留开发阶段的成功与失败对照。

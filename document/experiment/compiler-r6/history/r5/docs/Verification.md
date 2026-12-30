# 构建和验收记录

## 如何重复

解压后在 `Verto-v2` 根目录执行。下列三条命令任选一条。每次运行单独创建新的构建目录。

```sh
sh verify.sh
sh verify.sh --replay logs/final/summary.json
sh verify.sh --core-only
```

第一条从原始 v15 重建，运行发行版和原版测试，并生成新随机种子。第二条只从随包记录读取三项种子，所有程序、执行和统计重新产生。第三条省略原始 v15 的 Node.js 测试回放，仍会核对原版存档、引导链和所有发行版检查。用 `--out build/proof2` 可指定尚不存在的目录。需要同时测两阶段时，加 `--measure-jobs 2`。

本次使用 64 位小端 Linux、GCC 14.2.0、Python 3.12.14、GNU patch 2.8 和 Node.js 24.22.3。检查依赖常用 GNU 工具和 Python 3.10 以上版本的标准库。保留 Python 断言。无外部包下载。只重建编译器时可单独运行 `sh release/rebuild.sh`，只需 shell、GCC 和基础文件工具。

[完整日志](../logs/full-run.log) 与 [分项记录](../logs/final/summary.json) 来自干净解压目录。该次运行在写入说明、补充组合测试及清单前进行，共 26 项。成品包的验证入口另含 `DELIVERY.sha256` 校验和 [组合测试](../tests/mixed.py)，共 28 项。清单覆盖除清单自身以外的全部归档文件。`HANDOFF.sha256` 只核对初始交接文件。日志中的临时目录是当次运行路径。`$RUN` 表示该次构建目录，`$ROOT` 表示工程根目录，解释器路径可换为本机的 `python3`。

## 从种子到发行文件

| 对象 | SHA-256 |
|---|---|
| [原始 v15](../baseline/Verto.elf) | `e3969c30d45ebc8cb3984a9442d549910f989d0c5c855b53b9bd2da96c6b6f9e` |
| [发行源码](../release/Verto.vt)，266,772 字节 | `6f813654ccf12d28f06d5e25350f7301ab328f854912cab6e4c28dc85c7b67d9` |
| [发行 ELF](../release/Verto.elf)，766,456 字节 | `ff85b7d2a9447526b7b73a9ac1547c42e338e9edf59764f2bcde5a1c1dec4270` |
| 固定 Core，670 字节 | `b9f940eb35a24c8d3fcfd479edda42654886f4e311c75db421f48c7b67a62666` |
| 内核源码片段 | `cf7e01767bbff73a4bdb7b5f1f5476f86c92cc98a06d100c17def11de474a5a4` |

[重建脚本](../release/rebuild.sh) 逐次将 `work/Bridge.vt`、`work/Verto.vt`、`tree/Verto.vt`、`bridge/Pages.vt` 交给上一步的编译器。再用 pages 复编 r3 作为旁路校验。work、tree、r3-again 与相应原件逐字节一致。然后从 pages 开始，连续三次直接提供同一个 `release/Verto.vt`。g1、g2、g3 与发行 ELF 全部逐字节相同。每步退出码为 0，marker 为 −1。

| 生成物 | 编译器 | 客体指令 | 累计分配 | 未归还峰值 | 堆前沿 | 栈峰值 | ELF 字节 | 回收扫描 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| bridge | v15 | 1,999,738,629 | 327,342,176 | 19,835,392 | 19,835,392 | 240 | 533,872 | 686 |
| work | bridge | 2,030,584,230 | 331,116,128 | 20,126,144 | 20,126,144 | 240 | 538,048 | 711 |
| tree | work | 2,088,707,901 | 337,312,896 | 20,525,728 | 20,525,728 | 240 | 547,856 | 760 |
| pages | tree | 2,092,621,443 | 339,261,312 | 20,545,344 | 20,545,344 | 224 | 548,904 | 705 |
| r3-again | pages | 2,089,891,727 | 338,587,040 | 20,525,728 | 20,525,728 | 224 | 547,856 | 769 |
| g1 | pages | 3,002,315,707 | 456,719,360 | 28,459,648 | 28,459,648 | 224 | 766,456 | 1,125 |
| g2 | g1 | 3,008,511,143 | 456,723,616 | 28,459,648 | 28,459,648 | 208 | 766,456 | 1,138 |
| g3 | g2 | 3,008,511,143 | 456,723,616 | 28,459,648 | 28,459,648 | 208 | 766,456 | 1,138 |

[实测数据](../logs/final/bootstrap.json) 中 `stages` 为上述记录。`image_sha256` 是本次运行的镜像，`input_sha256` 是输入源码，`output_sha256` 是编译所得文件。参见 [普通执行记录](../logs/final/rebuild.log)、[测量记录](../logs/final/measure.log) 及 [各阶段原始统计](../logs/final/allocation/)。

### 用量的口径

- `steps` 计入实际分派的客体指令，包含最后的退出系统调用。内存和文件大小的单位均为字节。耗时另以宿主的单调时钟记录。
- `allocated` 是输入构树和客体分配器每次领取 32 字节节点的累加，包含回收后再次领取的节点。`peak` 为同一时刻累计已领取且尚未归还的最大字节数。这个数可能包含已经不再使用但尚未回收的节点。
- `heap` 是客体堆前沿相对堆基址的增量。它和 `peak` 分别取得，本次恰好相等。`stack` 是运行内核栈寄存器相对栈基址的最大增量。客体统计均不计宿主解释器。
- 以 g3 为例，领取 14,272,613 次，其中 889,364 次领取新槽，13,383,249 次复用。归还 13,384,690 次，退出时还有 887,923 个未归还。第 2,992,296,497 条指令处记录 889,364 个同时未归还的节点。
- 引导和所有样例的编译都用原始 [Allocation.c](../baseline/check/Allocation.c) 重新运行。先核对每代内核与探针位置，再核对常规执行和计数执行的输出、指令数、前沿、栈、大小与各分配点总量。原始统计采用 gzip 压缩，解压后的字节哈希对应 `raw_sha256`。
- 仅在流式样例的执行测量中，为打印节点另计镜像区域和堆外可写区两项。例如 Methods 的第二类计数为 1。两项加上堆内打印数仍须等于实际输出字节数。[扩展位置](../tools/measure.py) 为 `sample_accounting`。状态 ELF 直接执行寄存器及普通内存操作，没有流式内核分配器或栈。本表以外的状态执行记录给出真实指令、地址和终态。

### 三代各自编译并运行的九份程序

下表每行在 g1、g2、g3 上分别执行。三份完整的 `programs` 记录相等。各客体执行成功。两个 Maze 在这里用演示输入，另外在验收中各运行 1,060 次。

| 源文件 | 编译指令数 | ELF 字节 | 运行指令数 |
|---|---:|---:|---:|
| [examples/Echo.vt](../examples/Echo.vt) | 63,142,317 | 6,464 | 13,886 |
| [targets/Copy.vt](../targets/Copy.vt) | 69,977,616 | 7,784 | 1,268 |
| [targets/Indirect.vt](../targets/Indirect.vt) | 70,591,624 | 7,928 | 1,132 |
| [examples/Cells.vt](../examples/Cells.vt) | 80,204,501 | 11,616 | 4,965 |
| [examples/Methods.vt](../examples/Methods.vt) | 68,394,067 | 6,976 | 820 |
| [tree/Maze.vt](../tree/Maze.vt) | 81,239,719 | 12,320 | 556,050 |
| [targets/Maze.vt](../targets/Maze.vt) | 80,214,216 | 12,160 | 563,016 |
| [targets/Swap.vt](../targets/Swap.vt) | 1,636,872 | 216 | 10 |
| [examples/Pointer.vt](../examples/Pointer.vt) | 7,672,983 | 328 | 25 |

另以交接包原始 [bootstrap.py](../accept/bootstrap.py) 和 `baseline/check/Guest.c` 从发行文件、pages 分别编译三代，逐字节核对并重新编译 Echo，检查 256 个字节。见 [独立验证报告](../logs/final/fixed-point.json)。

### 单独复测

以下命令从头执行自举、分配测量和 Core 访问核对。`build/fresh` 需要是新目录。

```sh
set -eu
mkdir -p build
sh release/rebuild.sh build/fresh
python3 tools/measure.py build/fresh --report build/check.json --raw build/raw --jobs 2
python3 tools/core.py build/fresh/guest build/trace --report build/core.json --symbols build/symbols.tsv
python3 accept/bootstrap.py release --seed build/fresh/pages.elf --out build/independent --timeout 480
```

## 验收证据

| 关卡 | 独立核对与实测结果 |
|---|---|
| Core 和内核 | [六份源码](../logs/final/core.json) 各含一份基准块，21 行有效代码。链接探针先复现完整发行镜像，再取得 [符号地址](../logs/final/symbols.tsv)。另在发行镜像上计数，编译 Copy、Swap、Positions、Cells、v1 对照和自身均经过六条 Core 规则。四个 v2 样例对旧投影入口的访问均为零，v1 对照分别为 1、1、3 |
| 单树语法 | [正反对照](../logs/final/structures.log) 42 个正例通过，42 个反例拒绝且配套对照通过。[形状观察](../logs/final/tree_shapes.log) 比对 599 个实际输入的先序分叉及空叶。[独立静态模型](../logs/final/tree-reference.log) 核对 34,491 棵树与 53,484 个冗余尾部 |
| 补充前端 | [前端回归](../logs/final/frontend.log) 共 53 份合法程序、112 次执行、44 份有成功对照的拒绝。另核对 128 个 ASCII 字符和十进制等价镜像及 7 个非法字面量 |
| 位置、内容与版本 | [Copy 和 Indirect](../logs/final/relations.log) 各 8 组。[规则版](../logs/final/positions-rules.log) 与 [原生投影版](../logs/final/positions-targets.log) 各 64 组形状和判等、7 组逻辑投影、1 次按需失败、6 次拒绝及 64 次寄存器传递。[结构回读](../logs/final/trees.log) 用 1,038 组四树输入核对复制、迁移、判等和重建，另有 530 个跨页 Name |
| 规则实验 | [普通规则](../logs/final/rules.log) 检查 15 组内容、4 组按需失败、9,216 组编码与 14 份拒绝。另核对变换寄存器和偏移、间接寻址及覆盖后的地址版本 |
| 机器入口与终态 | [19 类原始向量](../logs/final/machine.json) 全部通过。17 份镜像各编译一次，在固定 4 组与新生成的 128 组状态上各自执行，共 2,244 次。两种冲突次序均返回 E04、退出 1、普通编译零字节。详见 [Swap](Swap.md) |
| 映射与冲突 | [补充检查](../logs/final/platform.log) 覆盖 267 份源码、6,470 次状态执行、90 份有诊断拒绝。[执行证据](../logs/final/platform.json) 包括临时寄存器约束、指针改写、跨阶段快照、比较、权限、不同宽度、动态重叠、越界和未观察分支 |
| 连续调用和联合替换 | [额外实测](../logs/mixed.log) 先串联 [Increment 与 Swap](../examples/IncrementSwap.vt) 执行 256 次，再随机改变五个寄存器的位置和写入次序，混合旧值、常数与加法。150 份组合程序各执行 12 次，核对全部受保护位置、输出探针和整段内存 |
| 执行器 | [固定指令与错误](../logs/final/decoder.json) 10 正、18 反。另取 8 个实际 ELF 在结束调用前的直线指令，与原始 `accept/Raw.c` 差分 1,024 次，每次比较全部 32 个寄存器和 4,096 字节内存 |
| 两份 BFS | [显式状态](../logs/final/maze-tree.log) 和 [结构模板](../logs/final/maze-targets.log) 直接编译原稿，各 1,060 组字节完全相同 |
| 兼容与历史 | [严格兼容](../logs/final/compat.log) 101 份成功镜像与 46 次拒绝完全一致。[起步版](../logs/final/legacy.log) 174 项、128 个 ASCII 值、3 组局部及 7 组非法字面量通过。[历史差分](../logs/final/history.log) 与 v15 的 12 份镜像和 129 次执行一致。[原始 v15](../logs/final/v15-original.log) 单独完整回放 |

随机种子分别为机器 `7846205314156008`、补充平台 `5925988296989692`、逻辑树 `1862533125901499`。组合测试固定使用 `5543721129`，可用 `python3 tests/mixed.py ./guest release/Verto.elf --seed 123` 更换。固定向量使用 `42` 并与 `accept/example.json` 核对。机器参照的自测和真实镜像执行分开记录。

[阶段记录](../PROGRESS.md) 保留开发中的失败与修复顺序。交付检查没有遗留失败。机器约定与已知限制见 [Platform.md](Platform.md) 和 [Changes.md](Changes.md)。

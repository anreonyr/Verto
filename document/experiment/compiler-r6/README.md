# Verto 编译器 r6

r6 继续使用 Verto v2。编译器、兼容解析器、Core、Runtime、机器指令选择和 ELF 编码都从默认 v2 入口编译。发行编译器接受显式选择 `//%v1` 的历史源码。

从 [src/Main.vt](src/Main.vt) 开始读。日常修改只进入 [src](src/) 和 [模块清单](src/Modules)。[发行单文件](release/Verto.vt) 和 [RV64I 编译器](release/Verto.elf) 由这些模块再生。原版 r5 的所有文件在 [history/r5](history/r5/)。

**本包验证结果**为 r6 的 21 项、资源核对及 r5 的 28 项全部通过。G2、G3 和发行版直接自编都产出相同的 704,424 字节。[同机计时](logs/final/measure/timing.json) 对 r5 和 r6 各取三次自编的中位数。堆峰值从 28,459,648 B 增至 33,554,432 B，显式客体栈峰值从 208 B 增至 8,720 B。历史失败样例有一处未约定的内部标记变化，见 [兼容性说明](docs/Verification.md)。

| 想做的事 | 从这里开始 |
|---|---|
| 在本机编译、执行、换配置 | 本页下方的命令 |
| 找到某个概念的定义、理解两个调用路径 | [术语与代码阅读](docs/Architecture.md) · [规则位置表](logs/final/modules/locations.tsv) |
| 追踪一次分配、求值和回收，了解移植边界 | [Runtime 与目标](docs/Runtime.md) |
| 审查 v1 到 v2、Core 等价性与引导链 | [迁移与规则对应](docs/Bootstrap.md) |
| 定位每项验收、负对照和原始记录 | [验收与复现](docs/Verification.md) · [完整报告](logs/final/summary.json) |
| 查指令数、堆、栈和取舍 | [逐代成本](docs/Costs.md) · [逐程序数据](logs/final/measure/report.json) |
| 写 v2 规则或状态程序 | [语言约定](history/r5/docs/Language.md) · [机器约定](history/r5/docs/Platform.md) · [r6 任务书](TASK.md) |

两份语言与机器约定保留了 r5 的原文。其中提到编译器使用旧语法的段落描述的是历史版本。r6 的入口、Runtime 和自举链请以本页及 [迁移记录](docs/Bootstrap.md) 为准。

## 排布时推进位置

R6 在取尾串时推进固定包，只在原有读点要求地址和 Data 长度。越过最后一包仍可保留旧标签，读取越界位置才失败。R5 自编峰值的 347 个读者中，341 个在等待机器镜像的位置。各自自编时栈峰值从 13,928 B 降到 8,720 B，堆峰值均为 32 MiB。R6 多执行 0.725% 指令，多分配 1.548%，ELF 增加 1,864 B。

在 r6 目录运行 `make guest`、`python3 tools/cursors.py build/cursors` 和 `python3 tools/cursor_growth.py build/cursor-growth`。见[逐项推导](docs/Architecture.md#位置推进何时可以完成)、[边界用例与反例](docs/Verification.md#位置推进复验)和[共享、混排及自编成本](docs/Costs.md#位置推进的同输入对照)。

## 直接翻转指令奇偶位

R5 保留标签，逐条指令在 `.` 和 `*` 之间切换，末尾按原寄存器补齐。自编排布中的 500 次嵌套翻转全部消除。编译同一份 R4 源码，输出逐字节相同，少分配 500 个槽。各自自编时栈峰值从 24,192 B 降至 13,928 B，指令增加 0.016%，ELF 增加 184 B。

在 r6 目录运行 `make guest`、`python3 tools/alignment.py build/alignment` 和 `python3 tools/align_growth.py build/align-growth`。见[两个入口的观察顺序](docs/Architecture.md#奇偶性何时可以直接翻转)、[正反例与复验](docs/Verification.md#指令对齐复验)及[指令与栈的实测](docs/Costs.md#指令对齐的同输入对照)。

## 字段位置与项目路径

R4 让首个通过判重的字段负责观察共享来源，保留字段标识和顺序。固定同一份 R3 源码，栈峰值从 42,816 B 降到 24,192 B，输出相同。两版各自自编时，R4 多扫描一次堆，指令增加 1.03%，ELF 增加 600 B。

在 r6 目录运行 `make guest`、`python3 tools/field_order.py build/field-order` 和 `python3 tools/field_growth.py build/field-growth`。参阅[保留来源的原因](docs/Architecture.md#字段位置要观察到哪里)、[30 个首错变化的复现](docs/Verification.md#字段位置复验)和[资源分解](docs/Costs.md#字段位置的同输入对照)。

## 规则检查与分组

执行 `make guest build/observer`，再运行 `python3 tools/completion.py build/completion` 和 `python3 tools/rule_walk.py build/rule-walk`。R3 在分组时按原顺序逐行检查，包括不会执行的定义。同一份 R2 源码下，规则检查的最大遍历深度从 2,646 帧降至 204 帧，整个编译的客体栈峰值从 47,200 B 降至 42,800 B，输出不变。各自自编时 R3 的栈峰值为 42,816 B。见[观察顺序和适用边界](docs/Architecture.md#哪一层规则必须完整观察)、[失败与共享复验](docs/Verification.md#规则检查复验)和[分阶段计量](docs/Costs.md#规则检查的同输入对照)。

## 标签查询与桶内判重

在 r6 目录执行 `make guest` 和 `python3 tools/tables.py build/tables`。R2 相比 R1，用同一份源码编译，客体栈峰值从 103,624 B 降至 47,088 B，累计分配减少 398,400 B，输出逐字节相同。两版各自自编时，新版镜像大 984 B，指令增加 0.169%。参阅[中间表的读者](docs/Architecture.md#哪些写表操作需要立刻产生可查的表)、[标签表复验](docs/Verification.md#标签表复验)和[计量记录](docs/Costs.md#标签排布的同输入对照)。

## 声明收集与首错次序

在 r6 目录执行 `make guest`，再运行 `python3 tools/declarations.py build/declarations`。在 R1 的同输入对照中，声明收集改动让客体栈峰值从 452,848 B 降到 103,464 B，累计分配增加 1,327,296 B，输出 ELF 逐字节一致。参阅[观察顺序](docs/Architecture.md#名字表需要保留到哪一步)、[同输入与各自自编的区别](docs/Costs.md#声明收集的同输入对照)和[差分步骤](docs/Verification.md#声明顺序复验)。

## 跨批次观察回归

在 r6 目录执行 `make guest` 和 `python3 tools/snapshots.py build/snapshots`。请使用新的输出目录。20 份状态程序覆盖间接寻址、嵌套地址、加法、旧指针、别名、重复读取与非法地址。可从[保存旧内容的例子](logs/final/novel/snapshot-form.vt) 和[观察依赖的推导](docs/Architecture.md#保存的是哪一次观察) 开始读。

## 第一次运行

在 64 位小端 Linux 上解压，进入 `Verto-Compiler-r6` 目录。以下命令都从工程根目录执行。快速运行需要 GCC、GNU Make、shell 和常用的 GNU 命令行工具。执行器只解释本项目的 RV64I 客体。运行分发的 ELF 时使用下面的 `guest`。

```sh
set -eu
make guest
mkdir -p build
printf '\nMain [x, y] => [y, x]\n' > build/First.vt
./guest release/Verto.elf < build/First.vt > build/First.elf
printf AB | ./guest build/First.elf > build/result
printf BA | cmp - build/result
```

第一行空行是外部名称表。编译和运行的二进制结果走标准输出，JSON 统计走标准错误。普通编译拒绝时状态为 1，标准输出为空。以字节 2 开始的诊断请求有独立的返回约定。

换用完整迷宫和状态程序可以看到两种目标。前者给出 `RRDDRRUURRDDRRUURR`，后者交换 x5、x6，并保留 x7。状态程序从寄存器和 RAM 窗口开始运行，使用独立的状态执行器。

```sh
set -eu
make guest
mkdir -p build
./guest release/Verto.elf < history/r5/targets/Maze.vt > build/Maze.elf
./guest build/Maze.elf < history/r5/targets/maze.txt > build/path
printf RRDDRRUURRDDRRUURR | cmp - build/path
./guest release/Verto.elf < history/r5/targets/Swap.vt > build/Swap.elf
python3 history/r5/tools/rvstate.py --trace build/Swap.elf history/r5/examples/state.json
```

## 修改、发布与引导

每个模块的首行列出本模块负责的外部身份，后面是规则。`tools/publish.sh` 按清单搬运完整文件。名字行、顺序和 `;; @source` 定位行由 [Publish.vt](tools/Publish.vt) 生成。下面的命令分别从工程和单文件构建默认编译器。未修改时最后两个比较均应成功。

```sh
set -eu
make guest
mkdir -p build
d=$(mktemp -d build/edit-XXXXXXXX)
sh tools/publish.sh ./guest release/Verto.elf "$d"
./guest release/Verto.elf < "$d/Verto.vt" > "$d/edited.elf"
cmp "$d/Verto.vt" release/Verto.vt
cmp "$d/edited.elf" release/Verto.elf
```

完整重建只用随包 v15 种子、Verto 源码、GCC、shell 及 GNU 工具。无需联网。它会新建目录，重建历史链、交叉复编 r3，再以重建的 r5 读入纯 v2 发行源码，最后核对 G2、G3 和直接自编结果。

```sh
sh release/rebuild.sh
```

可在命令末尾加新目录名。已有目录会被拒绝。改动源码后的开发周期先把新产物保留在 `build/`。用同一发布源码连续编译到稳定，审查差异后再更新 `release/` 的两份再生产物。旧发行文件仍存在时，重建脚本会主动报告偏差。

## 更换一个目标决定

正式目标为 RV64I、ELF64、小端。字节流使用 Linux 的单字节读写和退出约定，状态程序使用项目规定的寄存器和 4 KiB 窗口。下面换成内存流服务。构建新的编译器时，宿主仍使用原服务。该编译器生成的 Echo 才使用缓冲服务。

```sh
set -eu
make observers
d=$(mktemp -d build/memory-XXXXXXXX)
sh tools/publish.sh ./guest release/Verto.elf "$d" src variants/buffer
./guest release/Verto.elf < "$d/Verto.vt" > "$d/compiler.elf"
./guest "$d/compiler.elf" < history/r5/examples/Echo.vt > "$d/echo.elf"
printf abcdef | VERTO_READS=-4,3,2 VERTO_WRITES=2,-4,1 \
    ./build/buffer "$d/echo.elf" > "$d/output"
printf abcdef | cmp - "$d/output"
```

将末尾的 `variants/buffer` 换成 `variants/layout`、`variants/registers` 或 `variants/v2` 可分别试验交换字段、换寄存器和复制指令、关闭旧语法入口。这三类产物用普通 `guest`。其余配置用于刻意制造资源压力。每个配置的替换范围写在 [tests/impact.json](tests/impact.json)。

## 完整复验

实测工具环境为 x86-64 Linux、GCC 14.2、Python 3.12.16、Node.js 24.24.0、GNU Make、GNU patch、GNU coreutils 及 `libLLVM-19.so`。完整验证使用 Python 3.10 以上版本的标准库、Node.js 24 和 LLVM 19 共享库。LLVM 只在独立解码对照中加载。无需安装 pip 或 npm 包。请保留 Python 断言。

```sh
set -eu
sha256sum --quiet -c DELIVERY.sha256
sh verify.sh
```

`verify.sh` 每次生成一个新目录，首行给出证据路径。目录中的 `summary.json` 列出命令、日志、关卡、种子和 SHA-256。失败时退出非零。每次都会重放 42 和 r5 的随包种子，再使用一组新种子。要复现本包记录的附加种子，可执行以下命令。

```sh
sh verify.sh --replay logs/final/summary.json
```

可选 `--out 新目录`、`--jobs 1`。后者降低并发，不改变覆盖范围。完整运行涉及十亿级客体指令和原始 v15 测试，耗时受机器负载影响。已归档的 [进度与失败记录](PROGRESS.md) 也保留了过渡阶段的反例。

## 复查归档

[package.py](tools/package.py) 的 `collect` 子命令从通过的验证目录收集证据，核对每一条命令日志和关卡引用的哈希。保留逐代计数、原始轨迹、测试程序和各配置的对照 ELF。宿主可执行工具和重复中间文件由构建入口再生。所有原始 r5 历史检查仍在 `history/r5` 内执行。

下面的命令在保留全部原始文件和执行位的解压目录中复核证据并重打同一包。输出必须放在目录外的新路径。时间记录与新随机种子会改变验证日志，重新运行的日志单独保留。使用相同 Python 和 zlib 版本才能对 ZIP 本身做逐字节复现比较。

```sh
python3 tools/package.py zip ../Verto-Compiler-r6-repacked.zip
```

## 适用范围

本次用离线执行器验证了 RV64I 及三个可替换边界。第二种真实操作系统、AArch64、x86-64 客体、其他文件格式及 32 位布局尚未移植。运行时假定单线程和普通内存。联合更新不会提供跨线程原子性、MMIO 顺序保证或故障回滚。

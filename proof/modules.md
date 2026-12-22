# 工程自举与验证

基线为 [61d65d5](https://github.com/anreonyr/Verto/tree/61d65d53f1ade8be667ddc6a087a70c582a34ab5)。工程的字段、模块职责、别名与有序分支见[工程说明](../document/project.md)。[Form 迁移记录](verification.md)中的字节数对应上一版编译器。

## 从现有种子重建

~~~sh
make clean
make selfhost
~~~

运行器加载 `seed/core.elf`，向它提供 `build/core.src`。每一代都用相同输入生成下一代。`make selfhost` 分别比较种子与第一代、第一代与第二代、第二代与第三代。四份文件均为 880,600 字节，摘要见 [generations.sha256](generations.sha256)。

`build/core.vt` 是 3,212 字节的普通 Core 工程程序。`build/core.src` 是 60,654 字节的完整输入，包含工程程序和具名源文件。两者分别记录在 [inputs.sha256](inputs.sha256)。源码文件决定模块的实现，求值后的工程描述决定哪些实现和名字参与装配。

## 从上个提交的种子交叉复核

这里回答新种子从哪里来。旧种子能编译普通 Core。先用它编译一份可读取工程包的过渡编译器，再让过渡编译器读取正式工程包。下面是本次迁移使用的顺序。只在追溯迁移时需要包含旧提交的 Git 仓库和 Bash。日常构建只依赖当前目录中的一个种子。

~~~bash
set -e
export LC_ALL=C
base=61d65d53f1ade8be667ddc6a087a70c582a34ab5
make build/run build/core.src
git show "$base:seed/core.elf" >build/prior.elf
git show "$base:core/native/public" >build/prior.names
cat build/prior.names library/{Sequence,Octets,Exact,Table}.vt \
    library/reader/{Lex,Group,Pattern,Scope}.vt library/{Evaluate,Tree}.vt \
    library/rv64i/*.vt library/LinkImage.vt library/project/*.vt \
    program/compile/Main.vt >build/transition.vt
build/run build/prior.elf <build/transition.vt >build/transition.elf
build/run build/transition.elf <build/core.src >build/from-prior.elf
cmp seed/core.elf build/from-prior.elf
sha256sum build/prior.elf build/transition.vt build/transition.elf build/from-prior.elf
~~~

| 输入或产物 | 字节 | SHA-256 |
|---|---:|---|
| 旧种子 | 804,248 | `9dac9cbf0c030e98a3de9afa88d1f1b083936754d91a76b3f3e2e4c4e5affb8b` |
| 过渡源码 | 57,335 | `fd21eb764bccd0e1fd89fc9f1ff7cfe4031a072c0595f2ffa96e6db5d4fd899b` |
| 过渡编译器 | 880,600 | `cadb5fdf7e611f9699eceaa7266935c5d6202961fe133ce879ea4bbaeca3f15e` |
| 模块化种子 | 880,600 | `bfc421fb24411323608feb19a9d33f1a6d8f5be7ce16e33448eb568908778dc6` |

两份同尺寸的编译器使用不同的名称环境和代码顺序，摘要不同。过渡编译器生成的结果与提交的种子逐字节相同。过渡源码和过渡编译器不进入日常构建。

## 全量验证

使用小端 64 位 Linux、C11、GNU Make、Python 3、libLLVM 19 和 Unicorn 2.1.4。运行器统计信息走标准错误。选择并行度时要为每个布局编译进程单独预留约 3.4 GiB 堆。内存紧张可用 `make verify` 串行执行。

~~~sh
set -e
make clean
make verify
for manifest in proof/*.sha256; do
    sha256sum --quiet -c "$manifest"
done
~~~

本次在同一台主机并行验证多个候选时，系统因内存不足终止了部分布局编译进程。保留已完成的构建，单独重建缺失的 `build/map.elf`，再依次生成 `build/replay-map.elf` 和 `build/replay-mixed.elf`。最终分别执行 `verify` 的全部依赖。可在仓库根目录按下列方式分组复核。

~~~sh
set -e
make all
make -j3 selfhost test-project test-core test-addi test-choice test-layout smoke test-native
make replay
~~~

| 验证对象 | 判据 |
|---|---|
| 工程解析 | 25 个成功工程，36 个拒绝输入和 4 个独立源码名称回归。22 个可用空串执行的成功工程同时检查解释结果和原生输出。编译器与解释器都必须拒绝 36 个无效输入 |
| 组合语义 | 计算与直接构造的工程等价。调整打包次序或加入纯再导出层均不改变示例 ELF。交换提供者保留输出，交换绑定改变输出。空模块再导出、菱形依赖、互递归、私有 Key 和缺失的 `Join` 各有对应测试 |
| Core | 解释器与 RV64I 对照 281 个 Form 期望结果，另拒绝 4 个无效捕获 |
| Addi | 每条输入路径对照 LLVM 的 5,088 项，包括 4,096 个立即数和 992 对寄存器 |
| Choice | 穷举 256 对 ADD 与 SUB，核对执行、最短路、操作目录及各移除一种规则后的结果 |
| 布局 | 对照原有 75 份程序摘要和其中 64 份历史基线。只改摘要文件中的相对路径，保留原有散列值 |
| 第三代重放 | 重新构建 12 个工具和示例 ELF、生成库包装和操作目录，逐字节比较全部 75 个布局样例 |

程序的检查由仓库内的 RV64I 运行器和 Unicorn 执行，没有使用实机。布局和 Addi 的部分指令编码另由 LLVM 对照。`make verify` 检查行为和代际一致性，随后的摘要检查还会验证当前提交指定的输入与产物。

## 成本与范围

新种子增加 76,352 字节。它包含读取工程包、解释工程描述、检查可见性和解析入口所需的规则。新种子编译本代工程时，运行器记录 4,924,661,009 步、堆 1,279,283,640 字节、栈 64,536 字节。这是整个自举输入的开销，包含编译器源码变化，不能把差值全部归到名称解析。固定点证明这些输入上可以重建同一份编译器，语义仍需由独立期望值、交叉执行和旧机器码摘要共同检查。

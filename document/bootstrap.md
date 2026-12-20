# Verto 实验 12 · 从源码到下一代 RV64I 编译器

本文记录 [V0 历史版本](../seed/v0.pat)。当前编译器的自举方法见 [V2](sequence.md)。

本次自举的输入是 16 个 Verto 源文件依次拼接成的 57,959 字节 ASCII 文本。输出是一个 535,207 字节的 RISC-V Linux ELF64 可执行文件，包含 206,820 字节指令。文件头、入口、代码和常量池均由 Verto 程序生成。

[种子](../seed/verto.elf) 与 B2、B3 逐字节相同。运行 `make v0` 可在 build/v0/local 下取得每代 ELF 和单独提取的 .rv64i 指令区。V0 已在仓库执行器及独立的 QEMU 10.0.13 上各自验证三代。未在 RISC-V 真机上实测。

## 1　复现

在小端 Linux 上进入仓库根目录，准备 make、C11 编译器、Linux ELF 头文件、shell 和 GNU coreutils。默认验证只需要种子文件、源码和执行器。

```sh
make clean
make build/run
sh tests/chain.sh build/run seed/verto.elf build/v0/local seed/v0.pat seed/verto.elf
```

也可以直接用同一份输入连续运行两次。运行期间没有任何中间 Image 文件。重定向的标准输出就是编译器写出的完整 ELF。

```sh
make build/run
build/run seed/verto.elf <seed/v0.pat >build/next.elf
build/run build/next.elf <seed/v0.pat >build/again.elf
cmp seed/verto.elf build/next.elf
cmp build/next.elf build/again.elf
```

当前仓库的 seed 和 v0 目标使用冻结输入。test、llvm 和 qemu 默认运行 V2。

| 命令 | 内容 |
|---|---|
| `make seed` | 从实验 11 的两个原始文件和 Python 3 种子求值器重建 B0，与种子文件比较。实测 Python 3.12 |
| `make test` | 从种子开始，经过过渡编译器完成三代编译、第二个固定点、恢复与失败路径验证 |
| `make llvm` | 重新验证三代，用 libLLVM-19 独立反汇编再汇编全部机器字，检查静态目标，需 Python 3 |
| `make qemu` | 使用 qemu-riscv64 在 build/qemu 下独立重建三代 |
| `make v0` | 重建 B0，核对输入摘要，再用仓库执行器和 QEMU 分别跑三代，并逐代比较 |

在 RISC-V Linux 上另可尝试直接执行 `chmod +x seed/verto.elf` 和 `./seed/verto.elf <seed/v0.pat >next.elf`，再用 cmp 比较。程序只使用 read、write、exit。输入应为本仓库的受信任自举子集。它还没有通用编译器所需的完整诊断或任意输入验证。

### V0 基线

V0 固定了 [d9bc915](https://github.com/anreonyr/Verto/commit/d9bc9154b267b1a454b9e747686d47f73e808778) 的 16 份源码按构建顺序拼接后的字节流、两个早期种子文件、种子求值器和编译器 ELF。[摘要清单](../tests/v0.sha256) 与 [检查脚本](../tests/v0.sh) 一起限定这一版本。后续语言变动可以形成新的稳定结果，保留 V0 以便回归对照。

在小端 Linux 上安装 Python 3、C11 工具链和 qemu-user，运行 `make clean && make v0`。可用 `QEMU=/path/to/qemu-riscv64` 指定可执行文件。[实测日志](verification/v0.log) 使用 Debian amd64 的 qemu-riscv64 10.0.13。仓库执行器从重建的 B0 开始，QEMU 只读取仓库中的种子 ELF 和拼接源码。两条链分别写到 build/v0/local 和 build/v0/qemu，每一步都执行各自刚生成的上一代。除链内比较外，脚本逐代交叉比较指令区和完整 ELF，并单独核对指令区的已知摘要。两条链共用初始编译器及源码，这能检查执行环境的差异，不能排除编译器自身一致重现的错误。

## 2　如何判定自举

B0 的构造仍使用一次外部种子。实验 11 的 [core.bin](../seed/core.bin) 和 [pool.bin](../seed/pool.bin) 运行原来的 File、compile，得到完整源文件的 Image。[种子求值器](../seed/eval.py) 读出原有 8 字节 Cell，对 Image 中的 Term 子句执行统一的绑定和调用，提供数值、向量和工作区读写。它没有 RISC-V 指令模板、符号表、重定位计算或 ELF 布局规则。这些来自下表中的 Verto 源码。

从 B0 开始，每一步都是一个独立进程，执行上一代文件，从 stdin 读同一份源码 S，向 stdout 写下一代文件。执行器启动时仅装载 ELF，寄存器清零，入口由 ELF 指定。它提供 RV64I 指令语义和三个系统调用，不向目标程序提供语法、规则、汇编、文件打包或符号服务。正常模式还拒绝将可执行段作为数据读取。[隔离验证](verification/isolated.txt) 的目录起初只有执行器、源码和编译器。

| 代 | 输入 | 结果 |
|---|---|---|
| B0 | 实验 11 前端、种子求值器与 S | 与种子文件相同 |
| B1 | B0 读取 S | 629,493,527 条动态指令，成功退出 |
| B2 | B1 读取 S | 代码和完整文件等于 B1 |
| B3 | B2 读取 S | 代码和完整文件等于 B2 |

[验证脚本](../tests/chain.sh) 使用 cmp 完整比较，SHA-256 用于外部复核。

| 对象 | SHA-256 |
|---|---|
| S | `1ad6ff0ea533ef3e7dd4914ff6a5876ac6dacd9a3f32ab305d43ed1e7b0a2181` |
| B1、B2、B3 的 51,705 条指令 | `7ab0cba3f2d88985d9ee3fadbed6cf3c9ee0e8605f60f04565cdff4f275d06a5` |
| B0 至 B3 的完整 ELF | `45e4838fe764970e8ff4eff580515b9173b2f77e4544f9ab81500ea7d72fb865` |

## 3　原宿主后端逐项迁移

Verto 最初以 Meta 为实验名称，实验 12 把实验 11 的宿主生成流程迁入了语言自身。构建时不链接旧 generate.c、lower.inc、encode.inc。旧的汇编文本和 sites.tsv 属于调试视图，这里没有复刻两个旁路导出器。独立工具可从 ELF 还原汇编。

| 原职责 | Verto 实现 | 具体变化 |
|---|---|---|
| read_image、plan、decode | [syntax](../source/syntax.pat)、[compiler](../source/compiler.pat)、[build](../source/build.pat) | 原 61 条规则不变，Finished 把 Image 直接交给 build，逐条消费 Code，省去 JSON 往返 |
| entry、link_plan、rx | [facts](../source/facts.pat) | 逆序登记同名候选及后继，按 Scan 的完整文本查找 8 个扫描入口，识别词法内联和直接转发 |
| analyze_target | [facts](../source/facts.pat)、[live](../source/live.pat) | 从结果向前传递 Use、Save、Arity，得到每个挂起点的 Fields 和求值槽位 |
| facts、generate | [facts](../source/facts.pat)、[control](../target/riscv64/control.pat)、[scan](../target/riscv64/scan.pat)、[value](../target/riscv64/value.pat) | 展开匹配、重复、调用、尾调用、构造、恢复和返回，生成 Block |
| 较长的后端 Term | [native](../target/riscv64/native.pat)、[ops](../target/riscv64/ops.pat) | 基于参数数量和表达式栈高静态分配位置，显式生成调用、返回与尾跳转 |
| lower、select | [link](../target/riscv64/link.pat)、[select](../target/riscv64/select.pat) | 展开 Block，Label 绑定当前 PC，真指令前进 4 字节，伪操作递归选择 |
| label、address、literal | [link](../target/riscv64/link.pat) | 区分规则和调用点的数字标识、命名标签、寄存器、指令格式和字符串。首次引用按指令次序分配常量池项 |
| load_registers、regno、bit_plan | [registers](../target/riscv64/registers.pat)、[isa](../target/riscv64/isa.pat)、[encode](../target/riscv64/encode.pat) | 从 33 个寄存器定义和 26 个 word 声明推导数值、固定字段、操作数掩码及切片 |
| arithmetic、operand | [encode](../target/riscv64/encode.pat)、[select](../target/riscv64/select.pat) | 第二遍解析 At、Here、Relative、High、Low、PoolOffset，检查位宽、符号与未编码的低位 |
| pack_word、finish | [encode](../target/riscv64/encode.pat)、[linux](../target/riscv64/linux.pat) | 把切片移到目标位并合并，SW 写出小端机器字，SB 写出文本，Verto 写文件头和三个装载段 |

原先的 C 生成器调用一组 Verto 规则。现在 build 自己负责遍历与调度，gen、select、relocate 在生成的程序中是普通的本机函数。输入共有 558 条声明，包括 61 条前端、412 条其他可执行子句和 85 条描述数据。描述数据含 8 条 scanner、33 条 reg、26 条 word、18 条沿用的 effect。执行环境负责具体指令语义，effect 不参与机器码生成。

## 4　两个调用约定

前端继续使用 B0 至 B2、V0 至 V2 作为三个绑定槽和三个求值槽。跨调用存活的值由反向分析选出，按 AfterRead、AfterRepeat、AfterCall 构造 Continuation。这里的 B0 寄存器名与上文的种子代号分属两个命名空间。

新的后端含有最多 9 个参数的左侧模式，右侧还有很长的 Block。因此从第一条 gen 开始的可执行 Term 子句改用显式内存帧。x19 保存当前帧基址，偏移 0 存链接，偏移 8 存输入，16 + 8h 存第 h 个中间值。非尾调用把新基址推进到刚消费的参数位置，返回后回退并覆盖该槽。尾调用直接恢复链接后跳转。该后端使用 RISC-V 自己的显式调用帧，不借用宿主 C 调用栈。两条路径均由 Verto 生成。

primitive 由 [ops](../target/riscv64/ops.pat) 中的 27 条 intrinsic 规则展开。它们包括有界位宽算术、按位逻辑、读取和写入、向量操作、严格求值的 pick 与 seq。数值写作 n123()。pick 的两个候选均会先构造，有条件的副作用放在后续子句内。编译器可以直接选用硬件运算，实验 11 的逐位表无需装进编译器。

## 5　布局与一处真实重定位

所有位置先按输出文件字节偏移计算。程序头映射时给代码和常量池加同一个基址。第一遍把指令和格式存入记录区，第二遍回填所有地址，无须在宿主中维护重定位表。

| 区域 | 地址或偏移 |
|---|---|
| ELF 头，三个 PT_LOAD | 文件 0 到 231，首段基址 0x10000 |
| 指令 | 文件 [0x1000, 0x337e4)，入口 0x11000 |
| 只读常量池 | 文件 0x80000，运行地址 0x90000，前 8192 字节为描述符 |
| 输入、临时区域、后端帧 | 分别从 0x100000、0x400000、0x800000 起 |
| 符号表、标签和指令记录 | 0x1000000 起 |
| 输出缓冲区 | 0x2000000 起 |
| Cell 与前端 Continuation | [0x4000000, 0x14000000)，两端相向分配 |

例如 B3 中 PC 为 0x1238c 的两条指令定位 Origin。

```asm
auipc x24, 1048575
addi  x24, x24, -660
```

对应机器字是 0xfffffc17 和 0xd6cc0c13。目标 0x110f8 与 AUIPC 的差为 −4756。上段取 −4096，低段取 −660。计算低段时以 ADDI 的 PC 减 4 为基准。这样二者共享同一个地址原点。

固定的 512 KiB 文件窗口让常量池具有稳定位置，代价是代码到池之间存在零填充。比较指令时只取入口到首个 PT_LOAD 文件末尾的部分。比较完整 ELF 时保留全部填充和常量。工作区依赖新进程中的零初始化，地址、容量、输入大小都受限。该版本不包含链接任意外部对象的系统链接器。

## 6　如何排除简单复写

[回归测试](../tests/check.sh) 将 seq 的指令选择增加一条保持值不变的移动。M1 先包含更新后的选择规则，M2 开始使用该规则生成整个编译器，M3 复现 M2。改回原始源码两轮后，M5 完整复现种子文件。该检查覆盖了规则自身与规则所产生代码之间的一代时间差。

另有四种后端错误通过先构造变异编译器、再运行它来触发。未定义目标、重复标签、越界 12 位有符号立即数、奇数 JAL 偏移全部退出且未写出文件。语法错误和未知调用也被拒绝。限制每次读写为 97 字节仍得到相同输出。兼容性测试只输入旧前端和扫描、寄存器、指令描述，恢复了旧的 18,840 字节代码与 2,290 字节常量池。

[完整日志](verification/test.log) · [ELF 头](verification/elf.txt) · [LLVM 对照](verification/llvm.txt) · [执行器 ASan 和 UBSan](verification/sanitizer.txt)

LLVM 检查了全部 51,705 条指令的解码和再编码，还核对了 1,710 条条件分支、5,216 条 JAL 和 75 对 AUIPC 加 ADDI 的静态目标范围及对齐。宿主执行器的消毒器检查关闭了泄漏检测。以上证据覆盖该编译器的自举、兼容性及一组反例，无法代替对任意 Verto 程序的语义正确性证明。

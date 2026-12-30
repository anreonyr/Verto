# Verto v2 编译器交接包 r5

在 Persistent 中执行 TASK.md。先读第 7、8 节，再读修订后的 Proposal.txt。完整 v2 编译器仍待交付。

## r5 的改动

**Site 只表示一棵树在 Cell 中的位置角色。** `Cell { s f }` 的 `&` 投影原样返回 s。目标机器用普通 Verto 规则解释 s，决定访问是否有效以及如何实现。不要把目标样例中的标签、字段、位宽或记录格式写进语言。

- 直接运行 `sh rules/test.sh` 可重现普通规则版实验，详见 rules/README.md 和 evidence/r5-rules.log。
- 新增 rules/Positions.vt 和目标源码 targets/Positions.vt。它们覆盖空树、原子、非列表 Pair、相同叶序的不同分叉，以及两套物理映射。测试程序将位置规则输出的传递记录原样交给 Move.vt，再执行它产生的机器码。
- 普通规则版通过 64 组树形与判等、7 个逻辑投影、1 个按需观察失败对照、6 个目标拒绝案例以及 64 次离线 RV64I 寄存器传递。使用原生 Cell 投影的目标源码仍在编译时被拒绝。这些实验没有完成自动机器绑定。
- tree/ 的编译器源码和 ELF 沿用 r3。旧前端 `Expand` 中的 `SitePart`、`CellPart`、`Triple` 有固定形状假设。保留引导源码，在开发副本中让 v2 投影绕开这些假设。无需修改 21 行 Core。

此前 r4 包与原始提案保留在原交付版本中。当前包的任务与验收可独立执行。

## 运行一个完整程序

在 64 位小端 Linux 上准备 GCC、Python 3 与常用命令行工具。从解压目录执行以下命令。

```sh
sha256sum --quiet -c HANDOFF.sha256
sh try.sh
```

脚本构建离线 RV64I 执行器，让 tree/Verto.elf 直接读取 tree/Maze.vt，执行所得迷宫程序，核对全部输出。示例路径为 `RRDDRRUURRDDRRUURR`。脚本在临时目录里生成程序，路径末尾的显示换行由脚本添加。

若要运行自己的程序，保留源码第一行作为名称表。没有外部名称时第一行留空，从第二行写 `Main input => input`。例如以下命令可把随包迷宫换成自己的源码与输入。

```sh
gcc -O3 -fno-crossjumping -fno-gcse -fno-tree-tail-merge -std=gnu11 work/Guest.c -o guest
./guest tree/Verto.elf < tree/Maze.vt > maze.elf
./guest maze.elf < targets/maze.txt
```

执行器将程序输出写到标准输出，将 JSON 统计写到标准错误。先核对编译退出状态，成功后再执行产物。

## 从哪里接手

- baseline/ 保存 Verto-Fusion-v15 原始快照。work/ 保存上代编译器、桥接源码和旧回归，保留两者用于重建。
- tree/ 是 r3 留下的可运行开发起点。请在副本开发。tree/Verto.vt 仍以旧语法编写，名称表之后单独一行 `//%v1` 显式选择兼容分组。新源码默认采用单树入口。标准注释为 `;;`，阶段版仍识别旧注释。两种入口共享后续处理，兼容标记仅选择旧分组，不能保证任意旧文件的所有内部行为均不变。
- 相对 work/Verto.vt，除兼容标记外，r3 的源码改动均位于第 3 节。固定 Core 的 21 行有效代码、注释和空行整块逐字节保留，仍只出现一次。阶段版 ELF 为 547,856 字节。
- TreeWalk、TreeSpine、TreeTail 处理分组、方括号与尾部。RowScope 将同级 `<-` 绑定转成有序局部候选，结构失配的空值在本地返回。IndexTree 使同一模式的重复变量复用已有树比较。复杂作用域、投影相互作用与最终诊断仍需继续验收。

## 复验 r3 的编译器结果

先构建上面的 guest。结构测试和迷宫直接读待测源码。独立的 Python 树枚举只用于核对表示。

```sh
python3 accept/structures.py ./guest tree/Verto.elf
python3 accept/tree_shapes.py ./guest tree/Verto.elf
python3 accept/tree_reference.py
python3 accept/maze.py ./guest tree/Verto.elf tree/Maze.vt
python3 accept/legacy_suite.py ./guest tree/Verto.elf
sh tree/rebuild.sh
python3 accept/bootstrap.py tree --out logs
```

| 检查 | r3 结果 |
|---|---|
| 单树语法 | 42 个正例均通过，42 个反例均被拒绝，各自的合法对照均通过 |
| 实际结构 | 599 棵树经编译、执行，先序编码保留每个 Pair、空叶和原子 |
| 独立模型 | 叶子取 Nil、a、b，最多 5 个 Pair，共 34,491 棵树，规范写法无碰撞 |
| 显式状态 BFS | 1,060 组输入的完整路径逐字节相同 |
| 历史回归 | 显式兼容入口通过原有 174 项检查、128 个 ASCII 字符等价测试、3 项局部候选及 7 项非法字面量测试 |
| 从种子重建 | v15 经 work/Bridge.vt、work/Verto.vt 构建 tree/Verto.vt。该阶段连续三代与随包 ELF 均相同，三代均完成迷宫样例 |
| 发行镜像复验 | 独立从 tree/Verto.elf 连续自编译三代，逐字节相同，256 字节回显通过 |

`evidence/tree-*` 保存 r3 结果。其余旧自举与回归日志来自 work/。structures-preflight.log 是旧版尝试新语法时的对照。evidence/r5-preflight.json 记录 tree/Verto.elf 尚未通过的五份目标文件。更早的预检和规则日志只作历史对照。引导脚本的临时路径只标识当次运行。

另行运行 `python3 accept/compat.py ./guest tree/Verto.elf` 可严格比较旧语法的所有编译输出和内部 marker。该检查当前返回 1。101 个成功产物逐字节相同，46 个拒绝均为空输出且状态为 1。后者中 44 个 marker 相同，Reject.json 的 missing result 从 21 变为 22，no parent expression 从 70 变为 79。原回归只要求这两项拒绝且无产物。保留严格差异检查，后续核实诊断位置与原因，勿以原回归通过替代这一项。

## 后续验收入口

1. 运行 `python3 accept/relations.py ./guest tree/Verto.elf`。targets/Copy.vt 测试逻辑 Cell 投影，输入 XY 应输出 AY，输入 YX 应输出 AX。targets/Indirect.vt 使用第一个字节构造位置并取回地址与内容。两份源码均要求恰好两个字节，失配时返回空。当前两项均在编译时被拒绝，见 evidence/relations-preflight.log。
2. 运行 `python3 accept/positions.py ./guest tree/Verto.elf rules/Positions.vt` 检查普通树版本。将最后一个参数换成 `targets/Positions.vt` 可复现 Cell 版当前的编译失败。新编译器要在这两份源码上都通过，另用实际机器入口验证联合更新与冲突。
3. targets/Swap.vt 测试真实机器输入、交换和观察。先运行 `python3 accept/machine_cases.py --self-test` 核对参照。accept/example.json 使用种子 42 和 4 轮。每轮包含 17 项目标状态与 2 项预期拒绝的冲突。仍须实现实际机器状态绑定、执行观测及独立对比。work/Guest.c 仅支持目前所需的 RV64I 子集和原有探针布局。
4. targets/Maze.vt 使用 `@Search`、`$`、局部更新和 `->`。执行 `python3 accept/maze.py ./guest tree/Verto.elf targets/Maze.vt` 可复现当前编译失败。完成后需让两个版本各通过 1,060 组完整路径测试。
5. 更新进度并执行 TASK.md 的所有验收。最终需补齐旧入口迁移、自举、性能与机器证据。保留种子和阶段版，最终单独交付 Verto-v2.zip。

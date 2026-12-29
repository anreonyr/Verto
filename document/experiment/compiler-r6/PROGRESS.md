# r6 追踪表

工作副本为本目录。history/r5 为冻结的发行包。后续从 src 维护，release 为再生输出。所有目标均为 RV64I 离线环境。

| 需求 | 入口 | 检查 | 预定证据 |
|---|---|---|---|
| A1、A3 | ReadRows、release/rebuild.sh | v2 独立引导、两种配置固定点与九个客体 | bootstrap |
| A2 | Core | 六规则差分、执行计数与破坏对照 | core |
| A4、A5、A6 | 模块、发布规则 | 再生、修改、回退、依赖与阅读路线 | modules、文档 |
| R1、R4、R6 | Runtime 领取、构造、扫描和归还 | 静态调用关系、冷启动、小堆、长链、隔离自编 | runtime |
| R2、R3 | 强制、发布、观察 | 别名、跨回收、快照、故障 | sharing |
| R5、T3 | 请求与系统适配 | 进程与缓冲服务互换、故障 | service |
| T1、T2 | 物理布局与寄存器 | 改偏移、换寄存器、换传递序列，检查访问 | targets |
| L1、L2、L4 | 语言前端 | 原始正反、两种投影、树、迷宫 | regression |
| L3、L6 | 状态实现 | 双种子真实执行和失败 | machine、platform |
| L5 | 显式旧入口 | 历史字节与新语义差分 | legacy |
| 7.4 | 新内核探针 | 核对客体用量与分配守恒 | measure |

## A · 起点
附录 A 五个哈希、原始 DELIVERY.sha256 通过。原 r5 自举、语法、规则、提案、平台与成本说明已读。运行 cd history/r5 后 sh verify.sh --out ../../build/start --replay logs/final/summary.json。见 logs/r5-full.log。下一步建立单独的 Verto 源码迁移检查并用 r5 直接读 v2 源。

## B · 纯语法检查点

从 r5 经 tools/Migrate.vt 一次性编辑得到 bridge/Syntax.vt。第一稿将内部键的每个旧投影都改为 v2 观察，编译成功，但自编在 24,000,000,001 步触发执行器上限。该记录按失败保存。检查表键、位域和字节的表示后改用重复变量，保留要求观察完整树的六处规则。修订后两次自编相同，重新编译第一稿也复现 r5 生成的同一 ELF。禁旧版开关两代一致，拒绝 tests/legacy-parts.vt，正式版输出 A。Core 比对 361 组停止结果和失败，4 组未停止前缀。日志见 logs/stages/b*。复现命令为 make guest 后 sh bridge/check.sh build/check-b，最近产物为 build/check-b/b.elf。下一项为 C，单一维护来源。

完整 A 复验已结束，28 项全部通过，475.673 秒。B 另过 r5 的 compat、legacy_suite、history、frontend 和 state_cases 对照。历史哈希与命令见 logs/stages/a.json 及 b-*.log。

## C · 模块与发布

sh tools/publish.sh ./guest history/r5/release/Verto.elf build/c。清单 src/Modules 规定顺序，逐个输入完整文件。名字行和带定位的单文件由 tools/Publish.vt 输出。以 r5 编译 build/c/Verto.vt 产生 G1，再由 G1 编译它产生 G2。两个 ELF 均与 B 相同，源码哈希差异来自分散的声明、职责注释与定位行。见 logs/stages/c.log。下一个变更为 ClaimSlot、MakePair、归还路径，随后移除临时 Transition 目录。保留 B 作为可恢复检查点。

## D · 贯通分配

在 C 上接入 Runtime/FreeList、Heap、Node 与 Compilation/Dependency，使用 Cell 保存旧链头、动态读取后继。联合编辑先给出新链头，调度器将最后读旧值的领取移到前面。Pair 先写子字段再发布标签。按 C 的发布步骤编译三代，G2 等于 G3。保持指令位置的过渡版可用原 Allocation.c 与 r5 位点交叉验证。把旧窗口步长改为 128 字节，双反转输入 0 到 127，检查 35 次扫描、131 次归还与 125 次复用。logs/stages/d* 为中间记录。旧观察器无法计入堆外静态输出，单独的常量 OK 对照会报打印数不合。E 要分开统计输出和分配。恢复可从 B 或 r5 种子直接编译发布源码。

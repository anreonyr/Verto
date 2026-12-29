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

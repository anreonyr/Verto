# 验收和复现

在工程根目录使用 `sh verify.sh`。全量驱动生成新的目录并返回非零失败状态。要重放本次附加种子，执行 `sh verify.sh --replay logs/final/summary.json`。两种入口都运行冻结历史链、重建 r6、实际编译执行、负对照、独立观察器和资源核对。清单已存在时还会在最前面执行 `sha256sum --quiet -c DELIVERY.sha256`。

[总报告](../logs/final/summary.json) 中 `checks` 按组记录实际命令、目录、退出码、时间及日志摘要。`gates` 关联每项检查与证据文件哈希，`seeds` 保存本次随机数。`$ROOT` 指工程根目录，`$RUN` 指本次新建的验证目录。复跑时由驱动重建中间产物。以下路径相对于本包 `logs/final/` 或一次复验的 `$RUN`，测试和源码路径相对于工程根目录。

## r6 的 21 项判据

| 项目 | 从哪里核对 | 通过条件与有区分力的反例 | 主要证据 |
|---|---|---|---|
| `A1` | Syntax/Dialect、tools/execution.py | 正式与关闭旧分派两种配置分别自编。关闭后纯 v2 仍通过，4 份显式旧输入只在正式版成功。检查实际入口和旧路径访问次数 | `execution/cases/dialect.json`、`execution/v2/coverage.json` |
| `A2` | Core/Rewrite、tools/core_diff.py | 比较新旧结果、失配、选中失败、延迟和停止前缀。六个唯一入口在流式、状态、自编均执行。破坏 Join 使三份普通输入全部失败 | `execution/diff/differential.json`、`execution/production/coverage.json`、`execution/mutation/negative.json` |
| `A3` | release/rebuild.sh、tools/independent.py | 重建种子链与 r3，G2、G3、direct 及发行版同字节。三代各编九个独立程序，19 次执行。与独立执行器比对每代 | `logs/rebuild.log`、`independent/result.json`、`measure/report.json` |
| `A4` | tools/Publish.vt、Main/Explanation | 模块直送和单文件各构建一次。把 OK 改为 Changed，两路图像和实际诊断同步改变，再撤销复原 | `modules/publication/publication.json` |
| `A5` | [代码评审](Architecture.md)、tools/review.py | 术语、两条路线、末次读取、发布点及错误责任可追到定义。用模块与发行行号核对文档，错误行号触发失败 | `modules/locations.tsv`、`modules/dependencies.dot`、`logs/review.json` |
| `A6` | tests/impact.json、tools/modules.py | 按预先列出的覆盖清单比较全部模块的 SHA-256 和引用闭包。跨通用辅助规则间接依赖 ABI 也必须被抓到 | `modules/impacts.json`、`variants/matrix.json` |
| `R1` | Runtime/Heap、FreeList、Collection | 从首槽到回收和复用。固定 32 槽恰满成功，多一项有界失败。空链不能读后继，错误头不能越界。独立可达性与归还集合一致 | `runtime/heap/witness.json`、`runtime/controls/result.json` |
| `R2` | Runtime/Delay、tests/runtime/Sharing.vt | 同槽同代跨回收，求值和发布均一次，两次读取同值。空输入真的选到故障 | `runtime/sharing/first/events.csv`、`runtime/sharing/witness.json` |
| `R3` | Machine/Version、Snapshot、Versions、NoRead、tools/snapshots.py | 保存初值、更新、同址再观察分别得到旧值和新值。20 个跨批次用例核对读写地址、宽度、寄存器改写顺序、探针与失败边界。只取 Site 或只覆盖时读次数为零。F 与 S、D、W 区分强制和丢弃 | `runtime/sharing/witness.json`、`novel/result.json` |
| `R4` | Runtime/Process、tests/inspection、Walk | 一份 ELF 回跳 0、1、32,769 次。收集器无需申请。插入嵌套申请必须拒绝 | `modules/graph/flow.json`、`runtime/heap/witness.json` |
| `R5` | Runtime/Stream、tools/service.py | 12 组读写，逐项比请求地址、数量、完成值、退出与已写前缀。EINTR 不推进游标，零写失败，晚失败不写任何前缀 | `runtime/service/results.json` |
| `R6` | tools/Observe.h、account.py、independent.py | G2 隔离后能编 S 及四个程序。自编及流程序实测构造、读取、求值、发布、回收和复用。被破坏的发布次序由观察器发现 | `measure/g3/run.json`、`runtime/heap/reclamation/run.json`、`independent/result.json` |
| `T1` | variants/layout、tests/runtime/Fields.vt、tools/alignment.py、tools/align_growth.py、tools/cursors.py、tools/cursor_growth.py | 同一非对称输入输出 BAABxyz，头尾读写地址恰好交换，新旧布局均有长链回收与共享。另核对 126 种排列、20 组观察和 14 组长串。位置推进检查 114 例和 36 组增长样本 | `runtime/targets/{default,layout}/Fields/addresses.json`、`alignment/result.json`、`align-growth/result.json`、`cursors/result.json`、`cursor-growth/result.json` |
| `T2` | variants/registers、variants/low | 换角色映射、临时池和复制指令，实际字与寄存器变化，输出及保护约定保持。临时资源不足触发 E05 | `runtime/targets/{default,registers}/Walk/reuse.json`、`runtime/targets/witness.json` |
| `T3` | variants/buffer、tools/Buffer.h | 缓冲适配器无原读写系统调用。相同授予下两边逻辑事务相同，部分授权按已完成部分核算 | `runtime/service/binary/buffer/service.csv`、`runtime/service/results.json` |
| `L1` | accept/structures.py、tree_shapes.py、tests/frontend.py、tools/declarations.py、tools/tables.py、tools/completion.py、tools/rule_walk.py、tools/field_order.py、tools/field_growth.py | 42 正、42 反及匹配成功对照，599 个结构输入。另 53 正、112 次执行、44 反、128 个字符对。附加 34,491 棵规范静态树。声明另有 18 正、34 反及长文件栈增长检查。标签表 48 例、10 组长表。规则检查 42 例、8 个项目对照、15 个分组用例和 4 组共享树。字段位置另有 64 个项目输入、9 个控制和 5 组长文件对照 | `logs/{structures,tree_shapes,frontend}.log`、`logs/all-shapes.json`、`declarations/result.json`、`tables/result.json`、`completion/result.json`、`rule-walk/result.json`、`field-order/result.json`、`field-growth/result.json` |
| `L2` | Copy、Indirect、两个 Positions、trees | 两种传递各 8 例，两个位置程序各含 64 组形状与 64 组转移。每个种子 1,038 组四树，另有 530 个跨页非字节名 | `logs/relations.log`、`logs/positions-*.log`、`logs/trees*.log` |
| `L3` | tests/machine.py、state_cases.py、mixed.py | 19 类 2,244 次、平台 6,470 次、组合 2,056 次。两种静态冲突与 90 拒绝另计。核对状态、探针、访问次序和独立解码 | `logs/{decoder,machine,platform,llvm}.json`、`logs/mixed.log` |
| `L4` | 两份 Maze、tools/novel.py | 每份 1,060 例与独立参照逐字节匹配，演示路径 RRDDRRUURRDDRRUURR。用额外种子改名、换顺序和映射，107 次执行，另有 20 次跨批次观察回归 | `logs/maze-*.log`、`novel/result.json` |
| `L5` | history/r5、tools/legacy.py | v15 原测试，起步版 174 项，旧源码 101 正、46 反，历史 12 个程序 129 次。分别核对约定诊断、退出及实际输出 | `history/logs/summary.json`、`compatibility/report.json`、`original-programs/report.json` |
| `L6` | Main、Machine、Target、Runtime | 普通拒绝必须为 1 且零输出，诊断另请求。动态地址、重叠、权限、未映射、临时池和已选失败有成功对照。陷阱不算拒绝 | `logs/platform.json`、`logs/decoder.json`、`runtime/controls/result.json` |

[逐代成本](Costs.md) 与 `measure/report.json` 共同核对资源。发布前还要在另一个目录重新解压，用 [首页步骤](../README.md) 从清单到示例、完整重建、完整验证，再核对清单。为避免改写已测试的 ZIP，外部复验记录单独绑定该 ZIP 的 SHA-256。

### 单独复验跨批次观察

从 r6 目录运行 `make guest` 和 `python3 tools/snapshots.py build/snapshots`，每次选择新目录。脚本编译独立源码，再用 RV64I 状态执行器记录实际访问。对照 [旧内容](../logs/final/novel/snapshot-form.vt)、[多一笔无关写入](../logs/final/novel/snapshot-store.vt) 与 [旧指针指向的内容已改写](../logs/final/novel/snapshot-pointer-store.vt)。前两者均应得到 17、34，第三者应得到 55、34。传入 `--compiler history/r5/release/Verto.elf` 可以用旧编译器作负对照，首例会报告先写 x5、再读两次 B。全量验收由 [novel.py](../tools/novel.py) 执行同一组测试，记录在 [novel/result.json](../logs/final/novel/result.json) 的 `snapshot-` 条目下。

如需扩大初态覆盖，在上一步之后运行 `python3 tests/extra/snapshot_states.py build/snapshots`。它对其中 14 份 ELF 各执行 256 组初态，用直接读写字节数组的参照核对结果、x5、探针和全部 4 KiB 内存。初态包括相同指针、窗口两端和写入命中被读取位置的情形。默认种子 39，可以用 `--seed 42` 更换种子。这项附加复验独立于 21 项验收。

## r5 的 28 个检查如何延续

冻结副本一律按原条件重放，结果看 [原 28 项命令及日志](../logs/final/history/logs/summary.json)。表中“复用”指同一脚本或自测另用于 r6，传入本次重建的 G2。“仅历史”保留旧身份约束。“替换”表示 r6 有不同的观察条件，历史侧的判据仍然启用。以下历史相对路径的根为 `history/r5/`。

| 原项目 | 处理 | 原约束、r6 判据和能使其失败的对照 |
|---|---|---|
| `delivery` | 仅历史 | 对照冻结包 DELIVERY.sha256。改动任何旧交付文件都失败。r6 另有独立的清单 |
| `handoff` | 仅历史 | 校验 HANDOFF.sha256，原交接输入有一字节不同即失败 |
| `baseline` | 仅历史 | baseline 种子及参照按原 SHA256SUMS 核对，不能换成后代 ELF |
| `guest` | 替换 | 原构建 work/Guest.c。r6 另建普通、观察和服务执行器，以原 v15 执行器独立比对三代。输出或共同计数不同即失败 |
| `rebuild` | 替换 | 原链要求历史三代相同。r6 增添 G1，按 G2 起比较固定点。错用 G1 会因字节不同失败 |
| `measure` | 替换 | 原工具依赖固定 PC。旧内核验证其片段后才使用旧观察器，新内核取重定位目录并独立扫描根。提前写标签、地址重合会失败 |
| `bootstrap-independent` | 替换 | 原 Pages 直接读历史源码。独立 v15 执行器改从重建的 r5 读 S，对照每份 ELF，再把 G2 单独拿出运行。缺少新目录或引用旧文件不能通过 |
| `v15-original` | 仅历史 | 以原工具跑 baseline/check/Verify.py 的原测试。保留原种子、来源和结果约束 |
| `history` | 替换 | 原测试比较历史镜像。r6 使用同组源码及输入，分别编译记录两镜像，再比 129 次行为。失败产生部分输出会失败 |
| `core` | 替换 | 旧 670 字节和历史地址仅属旧链。新块冻结 696 字节，逐例差分并从实际 ELF 地址取访问数。破坏 Join 后编译必须失败 |
| `compat` | 替换 | 旧版以镜像相同比对。r6 逐例记录旧新哈希，所有成功源码另取实际输入运行，检查错误、标记及输出。错序或错误诊断均失败 |
| `legacy` | 复用 | accept/legacy_suite.py，174 项含局部失败和非法字面量 |
| `tree-reference` | 复用 | accept/tree_reference.py 自测，检查模式和树的预期，单列为参照检查 |
| `machine-reference` | 复用 | accept/machine_cases.py 自测，核实 19 类参照的初末状态，另有真实 ELF |
| `rules` | 复用 | rules/test.sh 覆盖 9,216 个编码、14 份拒绝及 32 组新旧地址 |
| `structures` | 复用 | 结构拒绝与可通过的近邻输入配对。正式版和关掉旧入口的配置都跑 |
| `tree_shapes` | 复用 | 599 个静态结构输入。形状和叶序分开判定 |
| `relations` | 复用 | 空位置、同叶不同形和间接内容传递分别核对 |
| `positions-rules` | 复用 | rules/Positions.vt，分叉是否同址由位置映射决定，保留强制故障和拒绝 |
| `positions-targets` | 复用 | targets/Positions.vt，第二种映射将两个分叉区分为 x5 与 x7 |
| `frontend` | 复用 | 逐例执行正例并检查拒绝、对照、ASCII 字符与十进制等价 |
| `trees` | 复用 | 四树重建、复制、迁移、判等及跨页身份。重放附包种子、42 及新种子 |
| `maze-tree` | 复用 | tree/Maze.vt 按完整输出比对，非法或无路输入也按参照判定 |
| `maze-targets` | 复用 | targets/Maze.vt 独立编译同一输入集，路径只比较前缀不能通过 |
| `decoder` | 复用 | 固定字及 18 个反例，Raw.c 独立对照 1,024 次寄存器和 4 KiB 内存 |
| `machine` | 复用 | 原状态向量，含种子 42、窄访问、交换、旧地址和冲突反序 |
| `platform` | 复用 | 随机布局、别名、重叠、权限、活跃性、三阶段快照与错误类别，比较每次访问 |
| `mixed` | 复用 | 151 份源码，先加再交换及五寄存器混合更新，保留 64 位回绕 |

额外的 [静态树枚举](../tests/extra/all_shapes.py) 和 [LLVM 差分](../tests/extra/differential.py) 从 r5 的独立复验材料调整输入路径和报告接口。前者把结构交给实际编译器，后者对 335 份 ELF 独立解码，核对 10,770 次状态执行中的 174,495 步及 11,299 次内存访问。两者都在全量入口运行。历史自测次数没有并入这些执行次数。

## 有一个需要单独说明的观察差异

新内核生成的历史流式镜像会改变。每份都保留原、现 SHA-256 和执行记录。[工作版比较](../logs/final/compatibility/report.json) 含 101 份成功源码的 127 次执行，以及 46 份拒绝。[历史输入比较](../logs/final/original-programs/report.json) 中 FailingProjection 输入 127 个 Q 时，两边均退出 1、无输出。旧执行器为失败附带的未约定 marker 为 15，r6 为 0。

[观察逻辑](../tools/legacy.py) 检查了该样例的实际读取链。两边对象均为 Nil。旧实现曾借用字段保存遍历链，最终读出堆地址 268439520，取其中一字节为 15。新实现使用独立栈，Nil 上没有该链。只有在未约定 marker、起点同为 Nil、旧链确实指向当次堆内、新链全零时才按内部差异记录。对外规定的诊断以及编译拒绝标记仍逐项比较。详情可在报告里查 `prior_marker_path` 和 `current_marker_path`。

## 声明顺序复验

本节记录 [R1 提交](https://github.com/anreonyr/Verto/blob/22d32bd357f10db67220ad026fb0bde6d55db4ef/document/experiment/compiler-r6/README.md)与其前一版的对照。复现原始数字时在该提交上运行。声明收集改动编号 R1，新增回归归入语言验收 L1。矩阵中同名的 R1 仍检查堆。见[先后关系的推导](Architecture.md#名字表需要保留到哪一步)和[R1 的 L1 声明记录](https://github.com/anreonyr/Verto/blob/22d32bd357f10db67220ad026fb0bde6d55db4ef/document/experiment/compiler-r6/logs/final/declarations/result.json)。

[声明测试](../tools/declarations.py) 编译并执行 18 个成功例，逐个检查 34 个失败例的退出 1、空输出及失败参数的读取路径。把每一种错误单独运行，再将错误组合，要求实际选择与单错对照相同。字节错误按约定值检查，符号按同一镜像的完整身份检查。另在 Main 后追加 256、1,024、4,096 行同名规则，要求产物不变，最后两个样本的栈增量平均每行小于一个 40 B 的读者帧。

完整验收不需要访问旧提交。单独复做两版对照时，在包含基准提交的 Git 工作树内进入本目录，使用新的输出路径。

```sh
set -eu
mkdir -p build/before
for file in Verto.vt Verto.elf
do
    git show "c6694b4f121299dd6d9932b88e7eb3ec9921c1e0:document/experiment/compiler-r6/release/$file" > "build/before/$file"
done
make build/observer guest
python3 tools/declarations.py build/declarations --reference build/before/Verto.elf
python3 tests/extra/scope_order.py build/before/Verto.elf build/order.json
python3 tests/extra/scope_cost.py build/before build/costs
```

[差分脚本](../tests/extra/scope_order.py) 将 19 段源码有序两两组合，再加入 3 个历史前端拒绝例。成功时比较 ELF 全部字节，拒绝时从构造、发布与归还事件恢复失败参数，比较空串、原子、对子及尚未求值的延迟实参。不会为了比较而强制延迟，也不比较不同镜像内的代码地址。[345 个结果](../logs/r1/order.json) 中 4 份 ELF、341 份失败参数逐项相同。开发时用同一组输入检验了两个候选。逐行强制环境改变 13 例，先检查完行头再逐行强制仍改变 8 例。例如重复 Apple 和未定义方法 Foo 同时存在时，应先看到方法错误。

其中 wrong-receiver-edit 与 whole-and-part 的原始 marker 分别从 101 变为 82、从 2 变为 236。两个值均来自堆指针的第 8 到 15 位，读取路径末端落在本轮分配的槽内。测试另加注释重试，检查指针来源。这两例没有约定字节标记，仍逐一核对失败参数。原有历史诊断和编译拒绝的断言保持不变。

[计量脚本](../tests/extra/scope_cost.py) 先检验每次生成的镜像，再写出 `build/costs/summary.json`。可与[同输入对照](../logs/r1/costs.json)逐字节比较。独立的资源对照和 345 例差分没有计入 21 项验收。

## 标签表复验

[R2](https://github.com/anreonyr/Verto/blob/ef7f352075c253d6bb0285efa7c08ad092173d13/document/experiment/compiler-r6/README.md) 在 L1 中增加[表的独立回归](../tools/tables.py)，验收矩阵中原来的 R2 仍检查运行时共享。测试把工程实际的 Tree.vt 和 Name.vt 与一个按输入字节选择分支的 Main 一起编译。旧版每次 Insert 返回一个表，新版在完成全部 Insert 后由 IndexLabels 给出表。两版共用相同的查询、故障与输出规则。

[R2 记录](https://github.com/anreonyr/Verto/blob/ef7f352075c253d6bb0285efa7c08ad092173d13/document/experiment/compiler-r6/logs/final/tables/result.json) 包含 29 个正常结果、19 个拒绝结果和 10 组长表输入。正常结果逐字节比较，拒绝要求退出 1、无输出，并且普通执行器与取址探针的计数和标记相同。还要求探针走到约定的字节原子。测试覆盖空表、空值、完整前缀、局部名与分支名、同名遮蔽、缺失、重复写入、延迟取值以及两个不同错误并存。

- 两个桶键都失败时，先放 A 再放 B，要先报 B。交换输入要先报 A。两次写入同桶但完整键的尾部都失败时也检查这两个方向。若把 GroupBucket 的已有桶键放到新行前匹配，前两个用例会交换结果。第三个桶键失败也不能抢在第二个之前。
- 只看单行表的外层，不要求坏键。查 B 时可以跳过 A 中的重复键。查 A 时，即使正在查另一个同桶键，也必须先处理重复写入。已命中 A 仍要看其他写入的桶键，但可不看异桶键的尾部或内容。
- 单桶输入以非空后缀作为不同的键，全部加上同一个首字节，最后查询该首字节构成的短键。分散输入从 64 个首字节取样，完整输出所有行。独立参照按桶首次出现的次序和桶内写入的逆序生成字节。每类取 0、32、128、512 和 1,024 行。要求 128 至 1,024 行间的平均栈增量小于每行一帧的 40 B。旧版两类输入分别是 80 B 和 40 B。

复现下面的 R2 数字请检出 ef7f352，并保留 Git 中的 R1 提交，命令从 r6 目录运行。选择尚不存在的输出目录。

```sh
set -eu
mkdir -p build/r2-before
ref=22d32bd357f10db67220ad026fb0bde6d55db4ef:document/experiment/compiler-r6
for item in release/Verto.vt release/Verto.elf src/Structure/Name.vt logs/final/execution/production/symbols.tsv
do
    git show "$ref/$item" > "build/r2-before/${item##*/}"
done
make guest build/observer
python3 tools/tables.py build/old-tables --compiler build/r2-before/Verto.elf --prior build/r2-before/Name.vt
python3 tools/tables.py build/new-tables
python3 tests/extra/label_cost.py build/old-tables build/new-tables build/labels
cmp build/labels/summary.json logs/r2/tables.json
python3 tests/extra/scope_order.py build/r2-before/Verto.elf build/r2-order.json
cmp build/r2-order.json logs/r2/order.json
python3 tests/extra/scope_cost.py build/r2-before build/r2-costs
cmp build/r2-costs/summary.json logs/r2/costs.json
python3 tests/extra/scope_stack.py build/r2-before build/r2-costs build/r2-frames.json
cmp build/r2-frames.json logs/r2/frames.json
```

两代的[表工作负载](../logs/r2/tables.json)另用观察执行器核算分配与回收。[345 个前端对照](../logs/r2/order.json)的 4 份 ELF 和 341 份失败参数仍相同。两处来自堆指针的内部 marker 分别从 82 变为 84、从 236 变为 239，见上节的取址说明。表测试的 19 个约定字节逐项相同。这些额外对照和[自编、同输入的计量](Costs.md#标签排布的同输入对照)没有重复计入 21 项验收。

## 规则检查复验

[R3](https://github.com/anreonyr/Verto/blob/ddc90bbc6c986383b53765e72f5a79985de9f347/document/experiment/compiler-r6/README.md) 的历史复验如下。新增检查都归入 L1，矩阵中的 R3 仍检查运行时观察。先读[分组前后的观察顺序](Architecture.md#哪一层规则必须完整观察)。

- [编译入口](../tools/completion.py) 覆盖 v2、显式 v1、缺入口、同名候选、嵌套分支、绑定、局部更新和未用的递归定义。[记录](https://github.com/anreonyr/Verto/blob/ddc90bbc6c986383b53765e72f5a79985de9f347/document/experiment/compiler-r6/logs/final/completion/result.json)中 9 份程序编译成功，共执行 12 次。33 份源码要求退出 1 且没有输出，其中 29 份检查失败路径末端的字节原子。空程序及缺少入口的 4 例只规定拒绝。把 Apple 和 Pear 交换位置，两次应分别先报 65 和 80。
- 另有 8 个项目对照。根单元给出恒等程序，另一单元 C 只声明 `@T [a]`，应产生同样的 ELF。将 C 改为 C!，单独校准非法路径的内部地址，本次为 `0x302cb00`。只加空正文 `F x =>` 或重复声明 Pear，分别先报 21、80。与 C! 同时出现时，保留字段必须先看到校准地址，去掉整个字段声明则先看到 21、80。试把 FieldNames 的 id 改成只含 key 的 Id，前一种输入就会先报 21。用完整地址区分内部身份与字节原子。
- [分组试验](../tools/rule_walk.py) 取实际的 Tree、Name 和从 GroupRows 起的规则，用只查入口的 Enter 隔离后续可达性。15 例包括行内头尾、行间、尾串本身失败和同名交错。另将同一棵延迟子树同时放在每条规则的模式与替换里，取 3、32、128、512 行。三行时的[指令记录摘要](https://github.com/anreonyr/Verto/blob/ddc90bbc6c986383b53765e72f5a79985de9f347/document/experiment/compiler-r6/logs/final/rule-walk/result.json)要求一个槽只强制和发布一次，两个子项按顺序各读一次，随后写一次完成证明，其余五次复用。另检查长串栈增长和每行的实际遍历次数。
- [345 个前端差分](../logs/r3/order.json)的 4 份 ELF 和 341 份失败参数分别一致。wrong-receiver-edit 与 whole-and-part 的原始 marker 从 84、239 变为 210、109。这里读到的是堆指针的一段，比较方法见[声明顺序复验](#声明顺序复验)。单独指定的首错字节全部相同。

复验这两版时，检出 ddc90bb，并在含有 R2 提交的工作树里从 r6 目录运行。先检查同输入，再核对各自自编。构建隔离样例的墙钟读数会变动，比较 [R2 分组](../logs/r3/before-walk.json) 和 [R3 分组](https://github.com/anreonyr/Verto/blob/ddc90bbc6c986383b53765e72f5a79985de9f347/document/experiment/compiler-r6/logs/final/rule-walk/result.json) 的 shared 与 witness 字段即可。

```sh
set -eu
mkdir -p build/r3-before
ref=ef7f352075c253d6bb0285efa7c08ad092173d13:document/experiment/compiler-r6
for item in release/Verto.vt release/Verto.elf src/Compilation/Loop.vt logs/final/execution/production/symbols.tsv
do
    git show "$ref/$item" > "build/r3-before/${item##*/}"
done
make guest build/observer
python3 tools/completion.py build/old-check --compiler build/r3-before/Verto.elf
python3 tools/completion.py build/new-check --reference build/r3-before/Verto.elf
python3 tools/rule_walk.py build/old-walk --compiler build/r3-before/Verto.elf --prior build/r3-before/Loop.vt
python3 tools/rule_walk.py build/new-walk
python3 tests/extra/scope_order.py build/r3-before/Verto.elf build/r3-order.json
cmp build/r3-order.json logs/r3/order.json
python3 tests/extra/scope_cost.py build/r3-before build/r3-costs
cmp build/r3-costs/summary.json logs/r3/costs.json
python3 tests/extra/scope_stack.py build/r3-before build/r3-costs build/r3-frames.json
cmp build/r3-frames.json logs/r3/frames.json
python3 tests/extra/rule_depth.py build/r3-before build/r3-costs build/r3-depth.json
cmp build/r3-depth.json logs/r3/depth.json
```

只删掉旧 LowerRules 的完整检查，重建[负对照](../logs/r3/negative.json)。预期脚本报告失败，21 例错误地生成了 ELF，6 例仍拒绝但先报了其他错误。限定规则名，避免改到 Execute 和 RunTarget。

```sh
sed '/^LowerRules /s/program :: #/program :: /' build/r3-before/Verto.vt > build/loose.vt
./guest build/r3-before/Verto.elf < build/loose.vt > build/loose.elf
if python3 tools/completion.py build/loose --compiler build/loose.elf
then
    exit 1
fi
cmp build/loose/result.json logs/r3/negative.json
```

## 字段位置复验

R4 的两项新增回归归入 L1。矩阵中的 R4 仍是运行时验收。先看[哪些位置必须观察](Architecture.md#字段位置要观察到哪里)和[长路径的开销](Costs.md#字段位置的同输入对照)。

[项目脚本](../tools/field_order.py) 将两个单元排成两个顺序。根单元用正常的恒等程序或未定义的 Pear。副单元名用 C! 或 A/1，分别在分量的后续字符和下一个分量的首字符失败。副单元有 `@T [a]`，再加八种后续内容之一。合计 2 × 2 × 2 × 8 = 64 组。每次拒绝都检查退出码 1、空输出，并用另编的执行器核对失败路径。

| 哪个输入先失败 | R3 与 R4 | 去掉字段位置 |
|---|---:|---:|
| 根单元排在前面且使用 Pear，先报 P | 16 | 16 |
| 先报副单元路径 | 48 | 18 |
| 未知方法、非法的 `$`、空正文、重复字段、重复声明抢先 | 0 | 30 |

先用两个单错校准内部地址，实测为 `0x302cb00` 和 `0x302cc00`。另有一个根单元错误与两组各三个对照，共 9 个控制。后声明的重复模板名和空字段表应先于路径失败。同一个模板中的第二个字段重名时应先报路径。两个负对照都额外错了这最后两例，未把它们计入原来的 30 例。

- [原来失败的改法](../logs/r4/negative.json) 用字段拼写代替传给 FreshField 的 Id，并在成功时重建不带位置的 Id。
- [只改成功构造](../logs/r4/only.json) 仍把原 Id 交给 FreshField，成功后才去掉位置。同样的 30 个原案改变。两组负对照在这 30 例中有 6 例终点不同，都是重复字段，前者到了 b，后者到了 Id 的内部身份。这说明位置遗漏和失败实参变化可以分别复现。
- [R3 记录](../logs/r4/before.json) 与 [R4 记录](https://github.com/anreonyr/Verto/blob/9cd3c2ad3eb88a1c794ae8140bf2adb1b1be84c9/document/experiment/compiler-r6/logs/final/field-order/result.json) 中，64 个输入和 9 个控制全部通过。校验的是校准过的终点，堆内经过的中间槽地址可以不同。
- [纯 v2 配置](../logs/r4/v2.json) 单独重放同一批 64 个输入和 9 个控制。第一次自举时该配置的入口没有传递来源，修正前后见[复验记录](../PROGRESS.md#r4--在首个字段通过时观察共享来源)。
- [长文件试验](../tools/field_growth.py) 只交换模板和填充行的先后。有效模板要求生成与无填充版本相同的 ELF，并运行方法验证 `xy` 原样返回。重复字段用单错校准，不能输出任何字节。[R3](../logs/r4/before-growth.json) 的后置模板每多一行需要一个 16 B 帧，[R4](https://github.com/anreonyr/Verto/blob/9cd3c2ad3eb88a1c794ae8140bf2adb1b1be84c9/document/experiment/compiler-r6/logs/final/field-growth/result.json) 的两类输入均不再呈现这种增长。

### 重放输入和负对照

要复验本节的 R4 原始数字，先检出 [9cd3c2a](https://github.com/anreonyr/Verto/blob/9cd3c2ad3eb88a1c794ae8140bf2adb1b1be84c9/document/experiment/compiler-r6/README.md)，从该版的 r6 目录运行，Git 需能读取 ddc90bb。下面的命令先重放当前版和基准，再构造两个预期会被测试拒绝的编译器。清单中的基准源码和镜像按原样取出，负对照只写到 build 下。

```sh
set -eu
old=build/r4-before
ref=ddc90bbc6c986383b53765e72f5a79985de9f347:document/experiment/compiler-r6
mkdir -p "$old/g3"
for item in release/Verto.vt release/Verto.elf logs/final/execution/production/symbols.tsv
do
    git show "$ref/$item" > "$old/${item##*/}"
done
for file in run.json pc.bin.gz
do
    git show "$ref/logs/final/measure/g3/$file" > "$old/g3/$file"
done
make guest build/observer
python3 tools/field_order.py build/r4-order --compiler "$old/Verto.elf"
cmp build/r4-order/result.json logs/r4/before.json
python3 tools/field_order.py build/new-order
cmp build/new-order/result.json logs/final/field-order/result.json
python3 tools/field_order.py build/closed-order --compiler logs/final/variants/v2/g3.elf
cmp build/closed-order/result.json logs/r4/v2.json
python3 tools/field_growth.py build/new-growth
cmp build/new-growth/result.json logs/final/field-growth/result.json
sed '/^FieldNames$/,/^FreshField /{s/id :: //;s/], id, /], key, /;s/^FreshField .*/FreshField [~, key, rest] => [Id [key] : rest]/;}' "$old/Verto.vt" > build/negative.vt
sed 's/^FreshField .*/FreshField [~, [?Id, key : _], rest] => [Id [key] : rest]/' "$old/Verto.vt" > build/only.vt
for test in negative only
do
    ./guest "$old/Verto.elf" < "build/$test.vt" > "build/$test.elf"
    if python3 tools/field_order.py "build/$test" --compiler "build/$test.elf"
    then
        exit 1
    fi
    cmp "build/$test/result.json" "logs/r4/$test.json"
done
if python3 tools/field_growth.py build/old-growth --compiler "$old/Verto.elf"
then
    exit 1
fi
cmp build/old-growth/result.json logs/r4/before-growth.json
```

### 差分和独立计量

继续沿用上面的 old 变量。[项目差分](../tests/extra/field_diff.py) 把 64 个原案扩到 6 种路径，再对每条路径加入 8 个签名、字段和形状对照。与[前端差分](../tests/extra/scope_order.py) 一样，接受时比较整个 ELF，拒绝时还原失败参数，不强制其中仍未完成的计算。marker 改变时要求两版终点均为堆内对齐的槽地址，并记录这两个地址。以下额外对照不另计验收项。

| 对照 | 逐字节相同的 ELF | 相同的失败参数 | 终点为堆槽且 marker 变化 | 其他差异 |
|---|---:|---:|---:|---:|
| [前端 345 例](../logs/r4/order.json) | 4 | 341 | 7 | 0 |
| [项目 240 例](../logs/r4/projects.json) | 6 | 234 | 3 | 0 |

原 64 个项目的终点均为字节或内部身份，无一来自堆指针。扩展项目里变化的三例是 A/C 下的 arity、arity-and-body 和 incomplete-tail。每例的两次槽地址可从 `marker_slots` 核对。以上 240 例包含原 64 组，统计时不能相加。

```sh
python3 tests/extra/scope_order.py "$old/Verto.elf" build/front.json
python3 tests/extra/field_diff.py "$old/Verto.elf" build/projects.json
cmp build/front.json logs/r4/order.json
cmp build/projects.json logs/r4/projects.json
python3 tests/extra/scope_cost.py "$old" build/r4-costs
cmp build/r4-costs/summary.json logs/r4/costs.json
python3 tests/extra/scope_stack.py "$old" build/r4-costs build/r4-frames.json
python3 tests/extra/rule_depth.py "$old" build/r4-costs build/r4-depth.json
python3 tests/extra/field_cost.py "$old" build/r4-collector.json
cmp build/r4-frames.json logs/r4/frames.json
cmp build/r4-depth.json logs/r4/depth.json
cmp build/r4-collector.json logs/r4/collector.json
```

## 指令对齐复验

R5 在 T1 中加入两个检查。矩阵里的 R5 仍指系统服务。对齐规则的适用范围见[两个初始位](Architecture.md#奇偶性何时可以直接翻转)，逐步计量见[对齐的同输入对照](Costs.md#指令对齐的同输入对照)。

[排列和首错](../tools/alignment.py) 直接取 Relocation.vt 的对齐规则，连同 Bits.vt 的 Invert 编译为独立程序。它在绑定物理寄存器前观察完整补齐指令。两种入口各遍历长度 0 到 5 的全部标签与指令排列，保留每项原序号。每个入口有 63 种，包括全标签、相邻标签、末尾标签和空串。另 20 个调用改变消费者需要的部分，9 个应成功，11 个应拒绝。拒绝时同时检查退出码 1、零输出和实际失败路径的终点。

例如，第一条指令的操作数会报 A，余串会报 B。读第一项外层应成功，读其操作数应报 A，舍弃它再读余串则应报 B。另用会失败的补齐寄存器验证偶数时不读、奇数时只构造指令不读、取操作数时才读。[R4](../logs/r5/before.json) 与 [R5](https://github.com/anreonyr/Verto/blob/93876bf78ecf08065ed742084dfd3acc44f8c3bb/document/experiment/compiler-r6/logs/final/alignment/result.json) 的 126 份输出、9 个成功结果和 11 个失败终点均一致。

[破坏性对照](../tests/extra/align_mutations.py) 每次只改一处。完整输出、竞争错误和失败地址见[逐例记录](../logs/r5/mutations.json)。

| 临时修改 | 排列输出改变 | 原先成功的观察改变 | 首错改变 |
|---|---:|---:|---:|
| 标签也翻转 | 62 | 1 | 0 |
| 匹配标签时用 `#` 先展开元素 | 0 | 6 | 4 |
| 流式补齐把 Zero 换成物理 0 | 31 | 1 | 0 |

第二行的 6 项全部从成功转为拒绝。竞争错误中，label-tail、word-tail 和 odd-tag 从 B 改报 A，label-tag 从 A 改报 B。若自行构造 `One AlignPackets [[Word [65]], Fault [~, [65]], 0]`，只让 One 匹配非空串，R4 能返回首项存在，R5 会先报 A。这里用 Fault 代替了两个实际调用者都固定提供的初值 `.`，此例说明为什么必须查清调用者。

[长串](../tools/align_growth.py) 对齐 0、63、64、499、500、4,095、4,096 条指令。直接代码只含指令，流程序在每条指令前加一个标签，末尾再加一个。完整读出每一个标签、指令和所需补齐后，分别比较相同奇偶性的短串和长串，栈增量不得超过一个旧等待位置的 48 B。[R4](../logs/r5/before-growth.json) 的输出正确但栈增长超限，[R5](https://github.com/anreonyr/Verto/blob/93876bf78ecf08065ed742084dfd3acc44f8c3bb/document/experiment/compiler-r6/logs/final/align-growth/result.json) 的 14 项全部通过。

### 与完整编译器交叉核对

纯 v2 的三代镜像一致。另用该配置运行相同的排列、观察和长串测试，夹具镜像和运行计数与正式版相同。用重建的 G1、G2 和 G3 各编译 9 个真实程序，27 份 ELF 与 R4 对应文件逐字节相同。另用种子 39 和 42 重放 7,168 个跨批次初态。

| 输入 | 输出相同 | 失败参数相同 | 其中堆槽改变了内部标记 |
|---|---:|---:|---:|
| [前端 345 例](../logs/r5/order.json) | 4 | 341 | 2 |
| [项目 240 例](../logs/r5/projects.json) | 6 | 234 | 8 |

前端的 wrong-receiver-edit 和 whole-and-part 以及项目中合法路径 C、A/C 的 receiver、arity、arity-and-body 和 incomplete-tail 记录了两次 `marker_slots`。每次变化都来自堆内对齐的地址。原先用于校准字段检测的 64 个项目输入没有标记变化。表中差分与破坏性对照独立于 21 项验收。

### 重放对齐和计量

本节命令和数值固定在 [R5 的 93876bf](https://github.com/anreonyr/Verto/blob/93876bf78ecf08065ed742084dfd3acc44f8c3bb/document/experiment/compiler-r6/README.md)。在该提交的 r6 目录运行。复现 R4 对照时 Git 还需能读取 9cd3c2a。选择新的工作目录，旧规则的长串检查预期在完整记录 14 项之后失败。

```sh
set -eu
make guest build/observer
d=build/align-check
mkdir -p "$d"
python3 tools/alignment.py "$d/rows"
cmp "$d/rows/result.json" logs/final/alignment/result.json
python3 tools/align_growth.py "$d/long"
cmp "$d/long/result.json" logs/final/align-growth/result.json
python3 tests/extra/align_mutations.py "$d/mutations.json"
cmp "$d/mutations.json" logs/r5/mutations.json
python3 tools/alignment.py "$d/v2-rows" --compiler logs/final/variants/v2/g3.elf
python3 tools/align_growth.py "$d/v2-long" --compiler logs/final/variants/v2/g3.elf

old="$d/before"
ref=9cd3c2ad3eb88a1c794ae8140bf2adb1b1be84c9:document/experiment/compiler-r6
mkdir -p "$old/g3"
for item in release/Verto.vt release/Verto.elf logs/final/execution/production/symbols.tsv src/Target/Image/Relocation.vt
do
    git show "$ref/$item" > "$old/${item##*/}"
done
for file in run.json pc.bin.gz
do
    git show "$ref/logs/final/measure/g3/$file" > "$old/g3/$file"
done
for file in logs/final/measure/samples/g?/*/sample.elf
do
    git show "$ref/$file" > "$d/sample.elf"
    cmp "$d/sample.elf" "$file"
done
python3 tools/alignment.py "$d/old-rows" --compiler "$old/Verto.elf" --prior "$old/Relocation.vt"
cmp "$d/old-rows/result.json" logs/r5/before.json
if python3 tools/align_growth.py "$d/old-long" --compiler "$old/Verto.elf" --prior "$old/Relocation.vt" 2>"$d/old.log"
then
    exit 1
fi
grep 'alignment stack grew with prefix' "$d/old.log"
cmp "$d/old-long/result.json" logs/r5/before-growth.json
python3 tests/extra/scope_cost.py "$old" "$d/costs"
cmp "$d/costs/summary.json" logs/r5/costs.json
python3 tests/extra/scope_stack.py "$old" "$d/costs" "$d/frames.json"
cmp "$d/frames.json" logs/r5/frames.json
python3 tests/extra/align_trace.py "$old" "$d/costs" "$d/trace.json"
cmp "$d/trace.json" logs/r5/trace.json
python3 tests/extra/field_cost.py "$old" "$d/collector.json"
cmp "$d/collector.json" logs/r5/collector.json
python3 tests/extra/scope_order.py "$old/Verto.elf" "$d/order.json"
cmp "$d/order.json" logs/r5/order.json
python3 tests/extra/field_diff.py "$old/Verto.elf" "$d/projects.json"
cmp "$d/projects.json" logs/r5/projects.json
```

## 位置推进复验

本轮 R6 对应矩阵中的 T1。矩阵原有的 R6 检查分配与回收。位置的实际入口和观察边界见[逐项推导](Architecture.md#位置推进何时可以完成)，栈和指令见[同输入对照](Costs.md#位置推进的同输入对照)。

[用例](../tools/cursors.py) 取用真实的 Origin、进位、字地址、标签、排布和宽跳规则。从三个序列中截取合法尾串，保留同一组复位串，直接进入边界位置。独立预期按整数计算，文件偏移每包加 8，虚拟地址加 `0x10000`，字位置取地址的第 2 至 20 位。R5 的 Locate 返回单个地址，R6 返回待检查的块长和地址串。夹具将两者各自的结果直接传给 PlaceCode，只有独立读取终点时才做相应的投影。

[R5](../logs/r6/before.json) 与 [R6](../logs/final/cursors/result.json) 都通过 114 个用例。其中 63 个结果逐字节相同，51 个拒绝均检查退出码 1、零输出和失败路径。A 和 B 指向不同字节。单参数的越界失败检查空尾和后续三个零值，这个检查单独不能区分两种单参数失败，因此竞争用例另放一个可辨的 A 或 B。

- 低位、中位和页号进位后重新读取原标签。检查两字共包、连续标签、融合跳转和 Reloc 的字内位置，复用同一个跨页起点放置三份不同的操作串。
- 在 `0xffff0` 放置融合的 Store 和 Recur，末位是 `0xffff8`。起点后移一包，短跳布局的末位就进入第 16 页。实际执行 Widen 后从原点排三个包，末位为 `0x100010`，紧随其后的标签虚拟地址为 `0x110010`。
- 从最后一包、已经越界的 Locate 结果和损坏的 Data 出发，分别丢弃终点、读取早先标签、观察后继或读取普通包。坏块与后继都可能失败时，仍先匹配后继。读取终点时按最近的块优先。另检查不读取键、操作数及 Data 中未用的字节。

### 哪些改动会破坏观察顺序

[单点破坏](../tests/extra/cursor_mutations.py) 在临时夹具里每次只换一处，重复全部 114 个用例。表中的变化相对未修改的 R6。详见[逐例路径](../logs/r6/mutations.json)。

| 临时改动 | 成功转为拒绝 | 首错改变 | 8,193 行空 Data 的栈 B |
|---|---:|---:|---:|
| 末包后仍沿通常路径求后继 | 5 | 7 | 240 |
| 保存 Recur 时要求当前位置非空 | 4 | 7 | 240 |
| OffsetPC 在交出候选位置前先读地址 | 4 | 17 | 240 |
| 块尾直接返回先前的计数 | 0 | 0 | 327,768 |

最后一行每增加一个空块就多等一个 40 B 的读者。实际版本在四档长度都只用 240 B。[增长检查](../tools/cursor_growth.py) 对每组的每个长度先完整核对输出，栈峰值相对最短样本最多允许再增加三个五字读者的空间。九组共 36 项，[R5](../logs/r6/before-growth.json) 保留原始读数，[R6](../logs/final/cursor-growth/result.json) 全部满足这个界限。该界限只用于这些样本。

### 与完整程序对照

关闭旧分派的纯 v2 编译器生成了相同的两个夹具镜像，重放结果、失败路径和客体计数与正式版相同。G1、G2、G3 分别编译 9 个实际程序，27 份 ELF 与 R5 的对应文件逐字节相同。另用种子 39 和 42 在 20 个快照程序的检查后重放 7,168 个初态。

| 对照 | 相同的成功镜像 | 相同的失败实参 | 其中内部标记字节改变 |
|---|---:|---:|---:|
| [前端](../logs/r6/order.json) | 4 | 341 | 2 |
| [项目](../logs/r6/projects.json) | 6 | 234 | 8 |

这 10 个字节变化均来自两个版本中不同的堆槽地址。前端涉及 wrong-receiver-edit 和 whole-and-part。项目涉及路径 C、A/C 的 receiver、arity、arity-and-body 和 incomplete-tail。对照还原实际失败实参并核对两侧末端地址的堆区和对齐，未发现实参或非堆标记不同。原先校准字段位置的 64 个输入没有标记变化。

### 重放位置与成本

在当前 r6 目录下选用尚不存在的目录。前一组复验只用本包，后一组还需 Git 可读 [93876bf](https://github.com/anreonyr/Verto/blob/93876bf78ecf08065ed742084dfd3acc44f8c3bb/document/experiment/compiler-r6/README.md)。[位置跟踪](../tests/extra/pc_trace.py) 只为临时执行器加记录，每个延迟按生成来源归类，打开和恢复逐次配对。按规则入口计数时要把循环入口与分支尝试分开。脚本另外按整次编译的峰值步数核对读者栈上的返回地址和目的槽。

```sh
set -eu
make guest build/observer
d=build/cursor-check
mkdir -p "$d"
python3 tools/cursors.py "$d/rows"
cmp "$d/rows/result.json" logs/final/cursors/result.json
python3 tools/cursor_growth.py "$d/long"
cmp "$d/long/result.json" logs/final/cursor-growth/result.json
python3 tests/extra/cursor_mutations.py "$d/mutations.json"
cmp "$d/mutations.json" logs/r6/mutations.json
python3 tools/cursors.py "$d/v2-rows" --compiler logs/final/variants/v2/g3.elf
python3 tools/cursor_growth.py "$d/v2-long" --compiler logs/final/variants/v2/g3.elf

old="$d/before"
ref=93876bf78ecf08065ed742084dfd3acc44f8c3bb:document/experiment/compiler-r6
mkdir -p "$old/g3"
for item in release/Verto.vt release/Verto.elf logs/final/execution/production/symbols.tsv src/Target/Image/Address.vt src/Target/Image/Relocation.vt
do
    git show "$ref/$item" > "$old/${item##*/}"
done
for file in run.json pc.bin.gz
do
    git show "$ref/logs/final/measure/g3/$file" > "$old/g3/$file"
done
for file in logs/final/measure/samples/g?/*/sample.elf
do
    git show "$ref/$file" > "$d/sample.elf"
    cmp "$d/sample.elf" "$file"
done
python3 tools/cursors.py "$d/old-rows" --compiler "$old/Verto.elf" --prior "$old"
cmp "$d/old-rows/result.json" logs/r6/before.json
python3 tools/cursor_growth.py "$d/old-long" --compiler "$old/Verto.elf" --prior "$old"
cmp "$d/old-long/result.json" logs/r6/before-growth.json
python3 tests/extra/scope_cost.py "$old" "$d/costs"
cmp "$d/costs/summary.json" logs/r6/costs.json
python3 tests/extra/scope_stack.py "$old" "$d/costs" "$d/frames.json"
cmp "$d/frames.json" logs/r6/frames.json
python3 tests/extra/pc_trace.py "$old" "$d/costs" "$d/trace.json"
cmp "$d/trace.json" logs/r6/trace.json
python3 tests/extra/field_cost.py "$old" "$d/collector.json"
cmp "$d/collector.json" logs/r6/collector.json
python3 tests/extra/scope_order.py "$old/Verto.elf" "$d/order.json"
cmp "$d/order.json" logs/r6/order.json
python3 tests/extra/field_diff.py "$old/Verto.elf" "$d/projects.json"
cmp "$d/projects.json" logs/r6/projects.json
```

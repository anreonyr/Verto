# 自编译中每次领取的存续与读取

在含有 `Verto.vt` 和 `Verto.elf` 的项目目录运行，依赖 Python 3、GNU C 和 64 位小端 Linux。

```sh
python3 check/Symbols.py > symbols.tsv
python3 check/Allocation.py . --map symbols.tsv > allocation.json
python3 check/AllocationTable.py allocation.json > allocation.tsv
```

位置表取自**正在执行的编译器**。若要改用固定输入，可加 `--input other.vt --expect expected.elf`，输出必须与所给参考文件吻合。未指定输入时默认自编译并核对本版自举产物。此项只核实采样对象，不约束跨版本输出。省略 `--map` 仍有逐地址数据和构造种类汇总。额外传入 `--trace new.tsv` 可导出每次领取的明细，需全新路径及约 2 GB 空间。

## 事件定义

- 每个位置占 32 字节。读入列表元素时记作 input。ClaimSlot,New 的每次执行按实际调用者分为 reserve、pair、pairBack、delay。记录最近一次来自用户区的 JALR 指令绝对地址 pc，输入用 0。规则取该地址或之前最近的链接标签，同址别名合列。这个分类说明机器执行落在哪个位置，内联或共用代码可能跨越源码规则边界。
- 同一地址重新领取时重置记录，按领取序号和地址共同识别。归还时刻为 Release 两条路径实际把位置加入空闲链时的指令序号。进程退出仍未归还的位置以退出截断，不能由此认定仍可达。所有间隔用客体执行指令数表示。
- reads 累计读取标签、头和尾字段的 Ld 或 Lwu 次数。纳入用户区、比较时检查形状及取子项、完成遍历、字面量测试、输出检查及写出。在同一字段重复读取两次就计两次。这一指标描述物理读取，不与源码的求值次数等同。排除回收、纯链路恢复、进度与缓存维护、捕获环境恢复及偏移 24 的管理字段。Shared,Ready 的整槽搬运另记 copies，三次字段读取算一次搬运。挂起项真正打开另记 forces，发布后仍在原位置发生的读取计入 postReads。
- read0、read1、readMany 以各次领取的 reads 分成三组。read0Copy0 还要求未作为搬运来源。headOnly 与 tailOnly 只约束相反子项没有读过，oneEach 要求头尾都刚好读一次，均允许额外的标签读取。单次运行没有读到某项，不能据此推断所有程序都可以删除它。
- firstLag、lastLag、readSpan、afterLast 分别累计产生到首读、产生到末读、首读到末读、末读到归还或截断的间隔。四者均只计有读的位置。age 累计产生到归还或截断的总间隔，ageFreed 和 ageAtExit 分开两组。表中 Mean 列按各自适用的领取次数求均值。usedBeforeScan 和 lastBeforeScan 分别统计首读、末读发生在该槽首次遭遇扫描前的领取数。survivedScan 和 survivedTwo 统计跨过至少一次、至少两次扫描的领取数，归还所在的扫描不算存活。
- allocated 是累计领取字节，包含输入及复用。peak 是尚未归还的最大字节数，heap 是退出时堆指针较起点的增量。peakAt 为首次达到最大值的客体指令序号，atPeak 是此时各来源占用的槽数。仅扫描期间会归还，所以在扫描开始前或退出时记录该阶段最大值。脚本检查各来源峰值贡献之和、分配与归还守恒、前沿与复用守恒及分类计数。
- 明细按归还或截断顺序写入。birth、first、last、end 为指令序号，firstPC 和 lastPC 为读取方绝对地址，未读时均填 0。released 为 0 表示截断，scans 表示期间开始的扫描总数，包含归还所在的扫描。
- 在首次达到全程堆峰的那条指令之后，将当时尚未归还的每个位置按其整次领取的读取史分成四组。neverReadAtPeak 表示从未读过，doneAtPeak 表示末读不晚于此刻，acrossPeak 表示峰前或峰时已读且以后还要读，unstartedAtPeak 表示首读在峰后。四者之和等于 atPeak。若后来出现更高峰，会在该次扫描归还前重设这四组统计。
- pendingAtPeak 要求峰后还有字段读取、载荷搬运或延迟打开。它不包括单纯为了回收或恢复路径而访问的元数据。printed 统计进入 Print,Write 读取头部的不同串节点，每次领取最多一次，并与实际写出的字节数交叉核对。printedAtPeak 取这批节点与峰时在用节点的交集。两个统计都按同一次领取归属，避免复用地址造成误计。

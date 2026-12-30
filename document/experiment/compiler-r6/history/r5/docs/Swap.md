# 跟踪一次 Swap

这个例子使用交接包里的 [targets/Swap.vt](../targets/Swap.vt) 原件。标准输入是这个文件的原始字节。宿主程序既不替换位置，也不产生传递记录。

```sh
make guest
mkdir -p build
./guest release/Verto.elf < targets/Swap.vt > build/Swap.elf
sha256sum build/Swap.elf
python3 tools/rvstate.py build/Swap.elf examples/state.json --trace
```

本次所得 ELF 长 216 字节，SHA-256 为 `0780e09b1de015cbfff3d4a6a4c9a0028f575f2e8eb49e8960a0c6cc1d64eb80`。对照 [bootstrap.json](../logs/final/bootstrap.json) 中 `programs → g3 → targets/Swap.vt`。其中 `compile` 为真实编译统计，`run.trace` 来自实际执行。

## 1 · 接收者与公共字段

```verto

Main machine => machine -> Swap

@Registers [a, b]
    Swap => $ {
        #a => #b
        #b => #a
    }
```

`TreeGroups` 登记有序字段 a、b。`Signatures` 确定 Swap 仅接收一棵接收树。`Receiver` 生成字段模式并保留整体，`ProvideTree` 按同一签名提供 machine。`UpdateFields` 和 `PatchForm` 在同一个旧作用域中处理两个右式。用 v2 语法写出这个例子的等价逻辑关系如下。

```verto
Swap [a, b] => [Cell { &a #b }, Cell { &b #a }]
```

## 2 · 选择观察边界

编译请求经 `CompilePacket` 进入原始 `Settle`。两个 `Endpoint` 分别携带入口和规则表。原始的 `Step → Apply → Connect / Join` 从旧端点中取出载荷。`Next` 再次调用 `Settle` 后停在 `entry : rules`。`ProgramImage` 用这一对值继续编译。

`@Registers` 模板的私有签名给出字段个数。`DefaultSites` 依次分配 `['R',5]` 与 `['R',6]`。`IncomingCells` 为位置附上初始内容依赖。两项的关系是

| Name | Site | 入站 Form | 要求的终态 Form |
|---|---|---|---|
| a | `['R',5]` | x5 的入站版本 | x6 的入站版本 |
| b | `['R',6]` | x6 的入站版本 | x5 的入站版本 |

私有 `Port(site)` 只在机器观察器中出现。`ResultCells` 收集需求，`ContentSource` 保留 `Prior`，`Mapped` 和 `RVLocation` 把读写两端落实到物理位置。简记为 `R5 ← Prior(R6)` 与 `R6 ← Prior(R5)`。

## 3 · 处理依赖环

两个目的寄存器在更新前都还有读者。先覆盖任何一个都会丢失旧内容。`ScheduleCopies` 找不到安全的第一个目的，`RetireCopy` 从可用池内选出 x11，保存旧 x5。`Redirect` 将旧 x5 的读者改用 x11。其余两次复制便可以按顺序执行。x7 受到保护。

`StateImage`、`Locate`、`ImageWords`、`RV64I` 共同生成最终指令与 ELF。下表中指令字按 32 位数值列出。文件中采用小端次序，首条指令的四个字节为 `93 85 02 00`。

| PC | 指令字 | 反汇编 | 执行效果 |
|---|---|---|---|
| `0x100b0` | `00028593` | `addi x11,x5,0` | 保存原 a |
| `0x100b4` | `00030293` | `addi x5,x6,0` | a 取得原 b |
| `0x100b8` | `00058313` | `addi x6,x11,0` | b 取得原 a |
| `0x100bc` | `00028e13` | `addi x28,x5,0` | 从最终 x5 观察 a |
| `0x100c0` | `00500f13` | `addi x30,x0,5` | 记录 a 的寄存器号 |
| `0x100c4` | `00030e93` | `addi x29,x6,0` | 从最终 x6 观察 b |
| `0x100c8` | `00600f93` | `addi x31,x0,6` | 记录 b 的寄存器号 |
| `0x100cc` | `00000513` | `addi x10,x0,0` | 成功退出码 |
| `0x100d0` | `05d00893` | `addi x17,x0,93` | Linux exit |
| `0x100d4` | `00000073` | `ecall` | 结束执行 |

## 4 · 观测真实变化

[初始状态](../examples/state.json) 和这次执行的结果如下。完整 4 KiB 内存没有变化。四个探针读出更新后的物理内容与绑定。

| 寄存器 | 执行前 | 执行后 |
|---|---|---|
| x5 | `0123456789abcdef` | `fedcba9876543210` |
| x6 | `fedcba9876543210` | `0123456789abcdef` |
| x7 | `5555aaaacccc3333` | `5555aaaacccc3333` |
| x11 | `0000000000000000` | `0123456789abcdef` |
| x28 | `0000000000000000` | `fedcba9876543210` |
| x29 | `0000000000000000` | `0123456789abcdef` |
| x30、x31 | 0、0 | 5、6 |

[core.json](../logs/final/core.json) 的 `traces → targets/Swap.vt → entries` 记录了编译期间各规则入口的实际访问。可与 [符号表](../logs/final/symbols.tsv) 交叉核对。下面的 PC 属于编译器，区别于上表中的客体 PC。

| 阶段 | 规则入口 | 十进制 PC | 次数 |
|---|---|---:|---:|
| 接收者 | ProvideTree | 693184 | 1 |
| 更新 | UpdateFields | 688912 | 1 |
| 构造 Cell | CellTokens | 681192 | 2 |
| 固定 Core | Step | 358160 | 2 |
| 建立入口 | IncomingCells | 601504 | 3 |
| 内容依赖 | ContentSource | 572144 | 2 |
| 读写映射 | RVLocation | 581400 | 4 |
| 并行复制 | ScheduleCopies | 552272 | 4 |
| 重定向 | Redirect | 553280 | 3 |
| 生成镜像 | StateImage | 501624 | 1 |

## 5 · 改变条件复验

- [Remap.vt](../examples/Remap.vt) 使用两棵不同的 Site 树、x9 和 x12。候选池为 x7、x13、x14，保护 x7 后实际选择 x13。只给一个受保护的临时位置时，无法完成环，编译诊断 E05。
- [swap_site.vt](../examples/machine/swap_site.vt) 改变两项的 Site。物理内容发生交换，探针记录的名称位置也发生交换。[swap_cell.vt](../examples/machine/swap_cell.vt) 交换两个完整绑定，原物理寄存器内容不变。三种结果见 [machine.json](../logs/final/machine.json)。
- [Pointer.vt](../examples/Pointer.vt) 的第一条指令保存 x9，第二条覆盖 x9。第一条 LD 位于 `0x100dc`，从 x11 保存的旧地址读取。第二条 LD 从新的 x9 读取。该例核对了先保存地址、覆盖后才读内存的次序。

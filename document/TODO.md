# Verto TODO

从 [SplitCommon.vt](../source/Layout/test/examples/SplitCommon.vt) 开始。现有两个入口已经统一了具名 `#v` 的语义，下一步要找出哪些匹配规则可以共用。已有结果见[验证记录](verification.md)。

## 1. 共用 Core 和布局入口的匹配规则

```verto
Read s[8] :: [x[4]] => Use ((*.), (..)) x (*...)
Use
    #v #v #v => Swap v
    _ _ _ => .
Swap [lo[2], hi[2]] => (hi, lo)
```

- [ ] 跟踪三个实参的六种排列。对照 [Core 的 Match 和 Capture](../source/Evaluator/source/Evaluate.vt)、[布局的 Match](../source/Layout/source/Mixed.vt) 与 [Unify](../source/Layout/source/Projection.vt)，逐步记录匹配边界、原对象、共同 Form 和运行时待比较的位。
- [ ] 把两个入口重复的分解、绑定和匹配失败处理提成普通的 `.vt` 规则。对仍需分开处理的步骤，给出能区分它们的最小用例。
- [ ] 将 `Use` 的共同约束分别交给 Core 解释器、[原生执行器](../source/Compiler/source/Machine/source/Runtime.vt)和布局入口。用各自的输出规则验证 `v` 可按 2+2 重新划分，`a :: #v` 中的 `a` 保留本次命中的结构和已有位置。确认布局入口只有最终的显式更新写回。

**验收**　六种排列得到相同的共同 Form。上例对全部 256 个输入字节，低四位为 1 时返回 4，其余返回 0，均不写内存。另用 `*` 和 `(*)` 检查普通模式仍能区分分组。

## 2. 让普通规则也能匹配空间信息

- [ ] 对照[投影规则](../source/Layout/document/projection.md)和 [Observe](../source/Layout/source/Projection.vt)，逐项推导 `@p`、`$n`、`Layout(c)` 在 Core 中需要哪些输入。分别检查纯构造串、连续字段和不连续拼接，说明信息缺失时哪一步匹配失败。
- [ ] 用普通串描述已有的基址、位偏移、跨度和子项。验证哪些投影可以通过普通解构得到，再删除重复的专用处理。
- [ ] 在两个入口复用同一组反例，覆盖同址不同长、等长不同布局、相同 Form 位于不同位置，以及填充位与匿名有效位的区别。

**验收**　[跨字节的九位字段](../source/Layout/test/examples/NineWrite.vt) 起点为 3，跨度为 9，替换后其余 7 位保持不变。`[a[3],5,b[8]]` 的跨度为 16，Form 长度为 11。取共同 Form 不凭空产生可写位置。

## 3. 扩大可自动选择表征的替换范围

[当前搜索器](../source/Choice/README.md) 处理 x5、x6 上的常量平移，用最多两步 ADD、SUB 构造候选表征，按实际指令数计费。

- [ ] 先选一个超出平移范围的最小例子，例如交换两个寄存器。写明哪些中间状态必须可观察，给出直接实现作为成本基线。
- [ ] 从[机器规则](../source/Compiler/source/Machine/source/ISA.vt)推导可逆的 E 和候选 G。逐个证明可解码且满足 `E(F(x)) = G(E(x))`，保留无法证明的反例。没有合格候选时使用直接实现。
- [ ] 对照[独立搜索与执行检查](../source/Choice/test/test_search.py)，计入进入、切换和退出表征的指令。分别检验逐步可观察和仅观察最终结果的程序。

**验收**　在声明的候选集合和搜索预算内，结果与独立最短路一致。检查回绕、未参与运算的寄存器和最终 PC，记录最短指令数及对应机器码。

## 回归验证

| 改动范围 | 先运行 |
|---|---|
| 匹配与投影 | `make test-core test-native test-layout` |
| 表征与指令选择 | `make test-addi test-choice` |

完成每项整改后运行 `make clean && make -j2 verify`，核对三代自举、工具与样例重建结果。若种子或参考机器码改变，在[验证记录](verification.md)中说明原因并附上新旧结果对照。

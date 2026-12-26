# 读一条规则，从三个字节开始

按地址递增，输入是 `03 11 22`。约定第一个字节表示整串的字节数，包括它自己。我们要保留它，交换后两个字节。

## 先找边界

~~~verto
Swap s[24] :: [n[8], a, b] => s{a => b, b => a}
~~~

~~~verto
Swap s[24] :: [n[8], a[8], b[8]] => s{
    a => b
    b => a
}
~~~

两条规则生成相同的指令。先读 `s[24]`，整串占 24 位。再读 `::`，右边的划分仍属于同一个 s。扣掉 n 的 8 位，还剩 16 位。短写法中，`a => b` 要求两个字段等宽，因而各得 8 位。

| 子串 | 位区间 | 交换前 | 两处替换都取原值 |
|---|---|---|---|
| n | [0,8) | 03 | 03 |
| a | [8,16) | 11 | 22 |
| b | [16,24) | 22 | 11 |

只改一个地方就可以看出推断依据。将整个结果改为 `(b,a)`，失去等宽依据，16 位有多个切点。保留原位交换并将 24 改为 23，剩下 15 位，找不到整数解。两个输入均被拒绝。[求解过程](../source/Language/Layout/document/intervals.md)列出了切点、对齐与剩余宽度各由哪条规则确定。

## 再读头部

~~~verto
Swap s[24] :: [n[8], a[8], b[8]] => s{a => Pick(n,b,a), b => Pick(n,a,b)}
Pick
    ((**......), next, _) => next
    (_, _, old) => old
~~~

短写法遇到 `02 11 22` 仍会产生 `02 22 11`。上面的 Pick 则只在头部等于 3 时选择新值。低位在前，`(**......)` 就是 3。头部为 2 时，两个目标选回各自的原值，内存内容保持 `02 11 22`。这个结论只涉及最终值，不能推断机器没有执行存储。

这里把宽度写全。若只把 b 包进 `Id b`，定义 `Id x => x` 足以证明等宽。[宽度推导](../source/Language/Layout/document/widths.md)可以穿过这样的调用。Pick 会根据 n 选择不同实参，无法按恒等调用推断。固定 24 位的规则可以直接匹配 3。要支持任意长度的正文，还要能从整串算出 3。

## 如果输入本身还描述了分组

~~~verto
Record bits => Open Decode(bits)
Open
    (s) => Checked (CheckExtent(s), s)
    () => ()
Checked
    (*, (n, a, b)) => ((n, b, a))
    (_, _) => ()
~~~

这里输入的是 [Encode](../source/Library/Structure/Description.md) 产生的描述串。Decode 读完一棵树的形状，再按叶子数读内容，成功时把树包成一项。Open 取回原树 s。[CheckExtent](../source/Library/Structure/Extent.md) 数出 s 中的字节总数，计入头部本身，最后一条成功规则再限定恰有三项。成功结果仍包成一项。结构损坏、总长不符或项数不对均得到 `()`。

编码只描述值。假如将正文读作 `[lo[3], 5, hi[8]]`，从 `03 00 00` 改成 `03 08 00` 只翻转了一个填充位。两次得到的有效内容和形状都一样。对原正文重新划分却能读回不同的低字节。要保留这种能力，须保留原输入。若还要写回，读者应能从规则里指出具体目标。

当头部也变长时，校验与构造还会分开。若每个头部字节携带七个数值位，126 字节的正文可以配一字节的 127，也可以配两字节的 128。Lengths 保留两个候选，不代替调用方作选择。

## 递归时看冒号

~~~verto
Join
    ((),ys) => ys
    ((x : xs),ys) => (x : Join(xs,ys))
~~~

~~~verto
Join
    ((),ys) => ys
    (((x) xs),ys) => ((x) Join(xs,ys))
~~~

这两份 Join 生成相同的可执行文件。冒号左边恰好取一项，右边取剩余子树。对于普通列表，余串可以是空串。遇到 `(* : .)`，右侧是一个 Bit，不能继续按列表连接。`(*,.)` 的右侧却是 `(.)`。两者都只有两片有效叶，不能单凭偏移和长度决定分组。

这也是读 [SameTree](../source/Library/Exact/source/Compare.vt) 的顺序。先沿每个配对的两个孩子递归，到达原子后才比较 Form。[Find](../source/Library/Table/source/Lookup.vt) 的 `((#key,item) : rest)` 取出一条表项再核对 key，剩余表项直接交给 rest。

## 读名字时追到声明

~~~verto
Initial () => !Free
Accept
    x :: ?Free => Confirm x
    _ => 0
Confirm ?Free => 1
Reset _ => Free
~~~

`!Free` 建立身份。Accept 的 `x :: ?Free` 同时做两件事，检查身份，保留命中的原实参给 Confirm。Reset 右侧的裸名引用同一声明。若将模式换成裸名 Free，空串也会命中该分支。

在[匹配器的 Unify](../source/Language/Evaluator/source/Match.vt) 中，`?Absent` 说明名字表里还没有这项，`(?Hit,old)` 则从已有绑定取出 old。读到 [Rev → Reverse → Flip](bindings.md) 这样的跨工程引用时，按相反方向查本地名、公开名和声明。换本地拼写不会改变 Rev 内部 Turn 的来源。

## 复验这些写法

[对读测试](../test/test_reading.py) 直接提取本页七段代码。布局入口运行全部 256 种头部与四组正文。Core 解释器和原生程序核对解码、总长及身份。分叉另用 [Tags 与 Outcome](syntax.md#4-递归分叉) 对照展开前后的成功和失败分支。

~~~sh
make test SCOPE=test/test_reading.py
make test SCOPE=test/test_foundations.py
make test SCOPE=Library/Structure
~~~

## 七个问题如何互相约束

读 `03 11 22` 时，先确定 `a` 与 `b` 对应的两次出现，再问它们的有效内容能否交换。把同一记录写成源码时，还要能从名称追到这两次出现。下面每行只改变一个条件，检查还能从哪些信息恢复结果。

| 问题 | 可由普通规则完成的部分 | 必须保留的信息及反例 |
|---|---|---|
| [#8 配对](https://github.com/anreonyr/Verto/issues/8) | [首尾分解、连接与交换](../source/Language/Compiler/test/test_pairs.py)都使用原有的配对和替换 | `(())` 的两个空子树都占 [0,0)，单改其中一个要知道它在左还是右。输出字节串仍需检查空尾 |
| [#9 切点](https://github.com/anreonyr/Verto/issues/9) | [两个步长的遍历](../source/Language/Layout/document/intervals.md)能等分已知的正规串。无条件恒等调用可以传递等宽条件 | 未知字段需要父组预算和约束。[写回两侧](../source/Language/Layout/document/widths.md)使用有效位数。去掉交换只构造 `(b,a)`，就无法从 16 唯一求出 8 和 8 |
| [#12 位置](https://github.com/anreonyr/Verto/issues/12) | 跳过的区间由父跨度和子项的起止点得到。实际地址决定可保证的对齐 | [五位的三种写法](../source/Language/Layout/document/ownership.md)使后项同址，却有不同的有效序号或子项数。声明要求也不能由实际地址反推 |
| [#13 结构](https://github.com/anreonyr/Verto/issues/13) | [Shape 和 Form](../source/Library/Structure/README.md)唯一恢复有限纯 Bit 树。观察 Cell 时一次遍历计算跨度和描述，省去另建宽度树 | 重新切开跳过的五位要保留原输入。描述可以复制，写入仍要找到原位置，检查重叠和可写性 |
| [#11 编码](https://github.com/anreonyr/Verto/issues/11) | [树描述](../source/Library/Structure/Description.md)和[计入自身的长度](../source/Library/Structure/Extent.md)可用递归规则读写。126 字节正文的总长既可为 127，又可为 128 | 唯一解需要选择条件。[五种编码](../source/Library/Structure/Encoding.md)表明按最短位串展平会混淆两个声明。数字保留拼写，Key 保留来源，定宽编码只解决字节边界 |
| [#14 身份](https://github.com/anreonyr/Verto/issues/14) | [分词](../source/Language/Reader/source/Lex.vt)、[展开](../source/Language/Reader/source/Paths.vt)与[身份解析](../source/Language/Reader/source/Identity.vt)各只有一份。换成裸名就可捕获 | 要在分叉前记录出现位置。同一条声明展开两次合法，两个同层声明重名则拒绝。引号中的 `"9"`、数字 `9` 与 `X9` 中的 9 由同一字节按不同边界读取 |
| [#15 模块](https://github.com/anreonyr/Verto/issues/15) | [导入、改名和再导出](bindings.md)沿同一绑定追溯，无需生成转发规则 | 首次引用需要提供方的公开名和实例。互递归能到达已登记的声明，纯别名环没有终点。交换导出顺序不改结果，交换定义分支可能改变结果 |

复验时可以从 [test_reading.py](../test/test_reading.py) 看同一个例子如何贯穿这些规则。完整验证用 `make clean && make -j2 verify`。如果只想检查字节与身份，运行 `make test SCOPE=test/test_alphabet.py`、`make test SCOPE=test/test_shared_reader.py` 和 `make test SCOPE=source/Language/Assembly/test/test_bindings.py`。

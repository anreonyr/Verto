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

只改一个地方就可以看出推断依据。将整个结果改为 `(b,a)`，失去等宽依据，16 位有多个切点。保留原位交换并将 24 改为 23，剩下 15 位，找不到整数解。两个输入均被拒绝。[求解过程](../source/Layout/document/intervals.md)列出了切点、对齐与剩余宽度各由哪条规则确定。

## 再读头部

~~~verto
Swap s[24] :: [n[8], a[8], b[8]] => s{a => Pick(n,b,a), b => Pick(n,a,b)}
Pick
    (**......) next _ => next
    _ _ old => old
~~~

短写法遇到 `02 11 22` 仍会产生 `02 22 11`。上面的 Pick 则只在头部等于 3 时选择新值。低位在前，`(**......)` 就是 3。头部为 2 时，两个目标选回各自的原值，内存内容保持 `02 11 22`。这个结论只涉及最终值，不能推断机器没有执行存储。

这里把宽度写全，因为当前推断不会穿过 Pick 的调用去求两个实参等宽。固定 24 位的规则可以直接匹配 3。要支持任意长度的正文，还要能从整串算出 3。

## 如果输入本身还描述了分组

~~~verto
Record bits => Open Decode(bits)
Open
    (s) => Checked CheckExtent(s) s
    () => ()
Checked
    * (n, a, b) => ((n, b, a))
    _ _ => ()
~~~

这里输入的是 [Encode](../source/Structure/Description.md) 产生的描述串。Decode 读完一棵树的形状，再按叶子数读内容，成功时把树包成一项。Open 取回原树 s。[CheckExtent](../source/Structure/Extent.md) 数出 s 中的字节总数，计入头部本身，最后一条成功规则再限定恰有三项。成功结果仍包成一项。结构损坏、总长不符或项数不对均得到 `()`。

编码只描述值。假如将正文读作 `[lo[3], 5, hi[8]]`，从 `03 00 00` 改成 `03 08 00` 只翻转了一个填充位。两次得到的有效内容和形状都一样。对原正文重新划分却能读回不同的低字节。要保留这种能力，须保留原输入。若还要写回，读者应能从规则里指出具体目标。

当头部也变长时，校验与构造还会分开。若每个头部字节携带七个数值位，126 字节的正文可以配一字节的 127，也可以配两字节的 128。Lengths 保留两个候选，不代替调用方作选择。

## 递归时看冒号

~~~verto
Join
    () ys => ys
    (x : xs) ys => (x : Join(xs,ys))
~~~

~~~verto
Join
    () ys => ys
    ((x) xs) ys => ((x) Join(xs,ys))
~~~

这两份 Join 生成相同的可执行文件。冒号左边恰好取一项，右边取剩余子树。对于普通列表，余串可以是空串。遇到 `(* : .)`，右侧是一个 Bit，不能继续按列表连接。`(*,.)` 的右侧却是 `(.)`。两者都只有两片有效叶，不能单凭偏移和长度决定分组。

这也是读 [SameTree](../source/Exact/source/Compare.vt) 的顺序。先沿每个配对的两个孩子递归，到达原子后才比较 Form。[Find](../source/Table/source/Lookup.vt) 的 `((#key,item) : rest)` 取出一条表项再核对 key，剩余表项直接交给 rest。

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

在[匹配器的 Unify](../source/Evaluator/source/Match.vt) 中，`?Absent` 说明名字表里还没有这项，`(?Hit,old)` 则从已有绑定取出 old。读到 [Rev → Reverse → Flip](bindings.md) 这样的跨工程引用时，按相反方向查本地名、公开名和声明。换本地拼写不会改变 Rev 内部 Turn 的来源。

## 复验这些写法

[对读测试](../test/test_reading.py) 直接提取本页七段代码。布局入口运行全部 256 种头部与四组正文。Core 解释器和原生程序核对解码、总长及身份。分叉另用 [Tags 与 Outcome](syntax.md#4-递归分叉) 对照展开前后的成功和失败分支。

~~~sh
make test SCOPE=test/test_reading.py
make test SCOPE=test/test_foundations.py
make test SCOPE=Structure
~~~

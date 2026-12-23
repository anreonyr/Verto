# 用同一条关系正向执行和逆向分解

## 先运行一份完整的源码

从仓库根目录运行。已有实验产物时可以跳过构建。

~~~sh
python3 -B experiment/run.py build
r=experiment/relation
build/run build/experiment/forward.elf < "$r/Cross.vt"
~~~

[Cross.vt](Cross.vt) 把 `(7,8)` 复制到两处。再把左侧的第一个元素和右侧的第二个元素对换，结果是 `((8,8),(7,7))`。命令行入口按原 Interpreter 的约定调用 `Main ()`，将返回列表中的拼写逐行输出。

[Build.vt](../Build.vt) 把 Interpreter 请求的 Evaluator 实例绑定到 [Closed](Project.vt)。[Step.vt](Step.vt) 每步在当前表达式中收缩一次调用。未完成的部分留在树中。调用先求实参，再按源码顺序用 [Relation.vt](Relation.vt) 将实参和子句对应起来。每发现一处需要代入的位置，就同时替换模式和结果里的对应出现。[Form.vt](Form.vt) 只给这个入口补充整串绑定和 `#` 投影。下面的双向求解只使用共享的结构规则。

[forward.py](forward.py) 把仓库原有的 Match.vt 及其依赖作为输入源码交给这个入口，三个观察依次返回 1、0、1。它们不参与构建实验解释器。还可以用以下例子观察 R5 的两种执行行为。

~~~verto
Main () => (Drop(OnlyZero(1)))
Drop _ => 9
OnlyZero 0 => 7
~~~

在 R5 上，原解释器输出 9。实验入口和原生 RV64I 程序都在 OnlyZero 处失败，退出码为 1，没有输出。这里按原生行为校验，即使外层丢弃参数，内层调用仍需成功。实验保留原解释器供对照。

## 给出结果，找回输入

默认查询给定 `Add` 的结果 `[1,2,3]`，寻找所有输入。

```sh
python3 -B "$r/demo.py"
python3 -B "$r/demo.py" --plain --layers 8
```

`Add a b` 每次把 `b` 的首项移到 `a` 前面。四个解中有一个是 `a = [3]`、`b = [2,1]`。两次运行都会找到四个解。请留意最后一轮还剩几个调用。

- 默认版本用 `Spine.vt` 逐条检查能否证明输入的外层串长之和等于结果的外层串长。只有证明成立且已知结构必然违反等式时才排除分支。这里第四轮后没有待展开调用。
- `--plain` 用 `Plain.vt`，不加载长度检查。即使到了第八轮，仍有一个未决的递归分支。找到四个解本身无法证明已经找全。

## 从两端补入信息

`Transfer.vt` 为递归增加第三个参数，每步拆开一对。让它和结果共用同一个 `"?r"`，就能用结果的结构限制展开。下面保存一个还不知道输入和结果的状态，再从它分别补入结果和输入。

```sh
snapshot=$(mktemp -d)/open
python3 -B "$r/demo.py" --plain --source "$r/Transfer.vt" --head Transfer \
  --args '["?a","?b","?r"]' --result '"?r"' --layers 2 --save "$snapshot"
python3 -B "$r/demo.py" --plain --resume "$snapshot" --result '[1,2,3]'
python3 -B "$r/demo.py" --plain --resume "$snapshot" --args '[[3],[2,1],"?r"]' --demand
```

快照包含规则、输入输出、未决调用和排除条件。每一步都会启动新的运行器，求解由 Verto 完成。第一次恢复得到四个分解，第二次得到唯一结果 `[1,2,3]`。`--demand` 遇到多种可行选择会先尝试其他调用。只恢复可信的本地快照，并沿用保存时的版本。删除元素的规则可能在结果为空时继续递归，不能照搬 `Transfer` 的写法。

## 范围与校验

`Position.vt` 用模式中的位置连接重复出现的变量。`Relation.vt` 把新约束直接替换到整条分支里。`Use.vt` 和 `Unfold.vt` 保留未完成的调用和先前模式的排除条件。例如 `Ordered.vt` 中，逆求 `F x = 2` 仍需排除 `x = 0`。更早的规则一旦匹配输入，即使其右侧失败也不会回退。

这里支持空串、配对、固定拼写、线性模式和已定义的调用。`09` 与 `9` 的拼写不同。方括号用于 JSON 和结果显示，源码用圆括号。查询中的 `"?名"` 表示未知项，每次补入都有独立作用域。投影等未支持的形式会被拒绝。展开轮数有界，状态不变且仍含调用时，求解尚未完成。

```sh
python3 -B "$r/check.py"
python3 -B "$r/check.py" --full
```

默认检查 17 个闭合程序、34 个逆向目标、140 个正向实例、遮蔽、自递归和错误输入等。`--full` 再用仓库编译器对照这 17 个程序，并编译运行 136 个求解用例，对照两个版本的解和失败行为。

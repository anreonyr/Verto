# 把 Rewrite 和归约程序都编成串

从仓库根目录运行。第一条已执行过时可以直接检查生成的串。

~~~sh
python3 -B experiment/run.py demo
t=build/experiment/trees
python3 -B experiment/local/reduce_tree.py < "$t/query.tree" > "$t/result.tree"
cmp "$t/result.tree" "$t/answer.tree"
~~~

[demo.py](demo.py) 先用 [Image.vt](../reflection/Image.vt) 生成四行规则 W，再用 RV64I 版 [Reflect.vt](../reflection/Reflect.vt) 算出 W′ 作为对照。接着把下面这一行和实际的 [Rewrite.vt](../reflection/Rewrite.vt) 一起编成一棵树，传入同一个 W。

~~~verto
Reflect w => Rewrite w w
~~~

[reduce_tree.py](reduce_tree.py) 只读一棵树。它不知道哪一段是规则，哪一段是 W。改写结果解码后恰好等于 W′。再将 W 和 W′ 分别传入双参数的 Rewrite，观察同一对 `(A : B)` 的 L，分别得到 A 和 B。

## 三条局部变化

用 O 表示空串，并置表示配对，按左结合读。比如 `O a b` 写成 Verto 就是 `((() : a) : b)`。[Local.vt](Local.vt) 的 Contract 实现三种情况。

~~~text
O O       n c  →  n
O (O f)   g x  →  (f x) (g x)
O (O a b) n c  →  c a b
~~~

第一、三条区分空和配对。第二条把同一个 x 送到两处。记 `K = O O`、`S(f,g) = O (O f) g`、`I = S(K,K)`。于是 `K a b` 取 a，`I a` 还原 a。编译时用以下三种情形消去自由出现的 x。

~~~text
[x]x       = I
[x]u       = K u                     若 u 中没有自由的 x
[x](u v)   = S([x]u, [x]v)          其余配对
~~~

对树结构归纳即可验证，给 `[x]t` 配上参数 a 后，能归约到把 t 中所有自由的 x 换成 a 的结果。按需实现可以让两个出现共享同一节点。直接操作前序串时需要复制子串。

## 从源码到树

[Export.vt](Export.vt) 通过仓库的 Reader 读取无工程头的源码。[lower.py](lower.py) 接收空、配对、变量和已定义的调用，将线性输入模式编译成对参数的形状检查和投影。它保留子句顺序，第一条命中后即使右侧调用失败也不重选。固定常量、未展开的投影和非线性输入模式超出这里的范围。

每个规则头都接收同一组函数和一个实参列表。递归调用只需取出相应函数，再把这组函数传给它。这样有限的编码就能表示相互递归。用 O 表示失败，`O value O` 表示成功，成功返回空串也有明确编码。嵌套调用的结果即使未使用，也必须先检查成功。

原始前序串用字节 0 表示空，字节 1 后接左右两棵子树。把树当作数据交给程序时，每个配对还要加一个 O，形成 `O left right`。下面的命令把 Rewrite 重新编译为程序树，单独核对它的编码。加 `--apply` 可以从标准输入读取一棵原始实参列表，直接生成闭合应用。

~~~sh
python3 -B experiment/local/lower.py experiment/reflection/Rewrite.vt Rewrite | cmp - "$t/rewrite.tree"
~~~

| 生成的文件 | 字节数 | 含义 |
|---|---:|---|
| before.tree、after.tree | 各 321 | W 和 W′，从零起算只有下标 30、31 不同 |
| rewrite.tree | 27,177 | 双参 Rewrite，8 个规则头、17 条子句 |
| reflect.tree | 28,375 | 加上 [Self.vt](Self.vt) 后只接收一份 W |
| query.tree | 29,021 | 将 reflect 应用于只含 W 的实参列表 |
| answer.tree | 645 | 成功封装的 W′ |
| local.tree | 16,251 | 将 Local.vt 的 Normal 编成程序 N |
| nested.tree | 74,297 | 将 N 应用于只含 query 的实参列表 |

`python3 -B experiment/local/check.py --full` 还会用 [demand.cpp](demand.cpp) 归约 nested，去掉一层成功封装后必须逐字节等于 answer。再解一次才得到 W′。最外层仍然需要执行三条变化的机制。

## 为什么需要指定求什么

令 `D = S(I,I)`，`Ω = D D`。[demo.py](demo.py) 让 `A = K O Ω` 与 `B = Ω` 指向同一个 Ω 节点。只求 A 时，一步得到 O 就够了。B 还指着那个可继续变化的 Ω。只看 Ω 内部，无法知道当前关心的是 A 还是 B。

[naive.py](naive.py) 每步只改写前序串中的一个出现。若优先处理最右最内的出现，Ω 先展开为 `(I D) (I D)`，两个 `I D` 分别花两步还原为 D。五步后 A 的全部字节恢复原样，确定的策略将重复这个循环。有可执行的变化、某次观察已有答案、整棵树已无可改写位置，三件事需要分别判断。耗尽轮数只说明还未完成。

[sites.py](sites.py) 则让每个节点只根据上一轮的邻居决定下一状态。[wave.cpp](wave.cpp) 用共享表示模拟两种同步次序。默认模式允许外层接收子树本轮的新根，`snapshot` 复制旧根并指向下一轮的孩子。对 query，二者分别需要 7,876 和 7,877 轮。共享按需执行需要 113,167 次局部收缩。轮数与收缩次数口径不同，不能直接比较速度。遍历、时钟、存储和停止检测仍由执行环境承担。

# 从本地调用回到原声明

从 `Run xs => Flip xs` 出发。读者只需要看三个地方，就能找出这一次调用的规则及其词法环境。

| 所在实例 | 本地拼写 | 怎样找到来源 |
|---|---|---|
| App | `Flip` | 导入 `("Text","Reverse","Flip")`，读取 Text 公开的 Reverse |
| Text | `Reverse` | 导入 `("Sequence","Rev","Reverse")`，将同一引用作为 Reverse 导出 |
| Sequence | `Rev` | 本地声明。按定义顺序匹配分支，在 Sequence 的作用域内解析 `Turn` |

Text 可以没有任何片段。改动 App 的本地拼写，只需同步修改调用和导入。即使 App 恰巧也定义了 Turn，Rev 内的调用目标依然属于 Sequence。

## 从实例建立接口

[路径](../source/Language/Assembly/source/Paths.vt)和[源码](../source/Language/Reader/source/Lex.vt)共用字母与数字的分类。工程地址里的 `/` 分隔非空路径段。每一段只允许字母、数字、下划线和连字符，不能以数字开头或单独写成 `_`。例如 `Kit/-9Demo` 里的连字符是路径的一部分，`Kit/9` 缺少合法的段首。直接装配和按需读取都要逐段检查。导出名、别名和入口名则要恰好构成一个源码名称。路径、声明和局部字段各有自己的使用位置。

[Describe](../source/Language/Assembly/source/Describe.vt) 把工程规则的输出读成普通串。这时导入项只含拼写。[Visit](../source/Language/Assembly/source/Visit.vt) 将提供方端口换成实例地址，按需收集描述和片段。[Compose](../source/Language/Assembly/source/Compose.vt) 在拥有完整输入后，按两个方向处理同一种绑定。

1. **向外提供。** `IndexUnits` 登记所有实例。`LocalNames` 将本地声明绑定到 `Head(key)`，`Imports` 将本地别名绑定到 `Outside(owner,name)`。共享原子沿用约定的身份。每次都用 `Put` 拒绝同层重名。`Expose` 从当前名字表选出要公开的绑定，未定义或重复的公开项在这里失败。再导出保留选中的引用。
2. **向内取得。** `Resolve` 读到 `Outside` 时，按实例地址找到相应接口，只在公开项里继续找。读到 `Head` 时返回身份。入口与所有局部名字共用此规则。`BindingsOf` 解析每个名字，连没有调用者的非法导入也会失败。`CompileAll` 把解析结果用于规则头和规则体。`LocateEntry` 另外检查入口身份确实对应一组规则，单纯的数据 Key 不能作入口。

之前接口只记“哪些名字公开”，查找时还要回到提供者的完整名字表。现在接口直接持有被选中的绑定，省去了另一次遍历公开清单验证名称和解析时回查私有名字表。代价是每项接口保留一个绑定引用。反复导入同一长链仍会各自沿链查找，当前没有额外的缓存。

## 为什么保留两遍和声明身份

- **相互递归。** A 的规则调用 B，B 的规则调用 A。登记完规则头后，每次解析在提供者的声明处就能结束。若先等 B 的所有调用解析完才登记 A，两者会互相等待。
- **纯别名环。** A.X 指向 B.Y，B.Y 又指向 A.X。路径上的同一对实例和公开名重复出现，却从未遇到声明。`Put` 在单次查找路径中检测重复，另一处独立引用不受影响。
- **首次导入。** 模式中的 `x :: ?Alias` 只能检查已经可见的身份，并保留实参。在入口尚未获得声明时，单靠这个模式无法取得 Alias。普通捕获只在当前规则内绑定实参，静态调用目标由 `CompileAll` 之前的名字表提供。工程规则可以产生接口描述，当前无需引入可调用的运行时捕获。
- **同源实例。** Left 和 Right 可以读同一片段，声明的源码位置相同，本地新建的 Tag 仍然不同。改为让两个使用方都导入 Left.Tag，二者就共享一个身份。分叉展开前由 [Identity](../source/Language/Reader/source/Identity.vt) 标记的同一声明在分叉中保持身份。

## 哪些边界不能从叶序恢复

[可执行对照](../source/Language/Assembly/test/test_bindings.py) 把同一份工程包分别交给解释器与原生编译器。入口参数为空时同时检查解释结果和实际执行结果。按需供给与跨层实例见 [test_demand.py](../source/Language/Assembly/test/test_demand.py) 和 [test_nested.py](../source/Language/Assembly/test/test_nested.py)。

~~~sh
make test SCOPE=source/Language/Assembly/test/test_bindings.py
make test SCOPE=Language/Assembly
~~~

| 对照 | 要保留的差异 |
|---|---|
| `09` 与 `9`，`0` 与 `()` | 数字原子按拼写匹配。直接改成最短数值会丢前导零，把零编码成空串会改变结构匹配 |
| `19` 与 `(1,9)` | 一个数字原子与两个数字原子，即使取 Form 也不相同 |
| `65`、`"A"`、`(*.....*.)` | 字节编号仍是数字原子，后两者的有效 Bit 顺序相同 |
| `Tag`、`"Tag"`、`(Tag)` | 固定身份模式命中声明产生的 Key。名称字节和多一层分组的值都不命中 |
| `X1c` 与 `Xq1` | 逐字节取最短低位在前的二进制后再展平，两者都是 `00011011000111100011`。现有名称表保留字节边界，两个声明仍可分别调用 |

因此本轮保留数字拼写和 Key 的声明身份。可以用 Bit 描述二者，但若普通配对能直接解构该编码，则旧程序会观察到新的内部结构。若手写同形 Bit 树与声明产生的 Key 要有不同的命中结果，单靠树相等无法区分两者。决定允许哪种观察后，才能更换编码。编译器内部的编号、驻留地址和源文件偏移都不作为跨实例的声明合同。

[语法](syntax.md) 规定普通结构观察与 Form 的区别。[机器运行时](../source/Language/Compiler/source/Machine/Runtime.vt) 还将原始输入字节映射到常量区。改变数字编码时应同时复核 [256 个字节的往返](../source/Language/Compiler/test/test_execution.py)、旧种子迁移、三代自举和公开目标的独立复现。

## 从模式走到机器指令

[Reader/Pattern](../source/Language/Reader/source/Pattern.vt) 把十进制记号的原拼写放进 `K`，把参数位置的普通名字放进 `V`。[Identity](../source/Language/Reader/source/Identity.vt) 先处理 `!X` 和 `?X`，所以它们到达模式读取器时已有确定身份。结果侧有实参的调用由 `InvokeTerm` 识别。下面三处比较回答的是不同问题。

| 读到的位置 | 依据 | 可替换的实现 |
|---|---|---|
| [Lookup](../source/Language/Reader/source/Scope.vt) 和 [Find](../source/Library/Table/source/Lookup.vt) | 同一名字域内的完整拼写 | 按首字节选择候选桶，桶内仍比较完整名字 |
| [Match](../source/Language/Evaluator/source/Match.vt) | 先区分空结构、原子和配对。两个 K 比较其已解析的身份 | 同一映像中，在身份和编号一一对应的条件下比较编号 |
| [LinkImage](../source/Language/Compiler/source/Image/LinkImage.vt) | 标准拼写的 0 到 255 对应输入输出字节，其余常量按首次使用驻留 | 编号和地址可随映像变化。公开名的别名应在驻留之前解析到原声明 |

将每个名称字节补到八位，`X1c` 与 `Xq1` 就各有三个固定边界。若保留的是每个字节的最短编码，也可以按字节逐项比较，但在取 Form 之前必须另外保留分界。两种方案都只解决拼写。将词法身份也改为公开的 Bit 编号，会让程序能够检查编号或手工重建它。此时调整声明顺序、重命名的结果可能被观察到。

当前选择保留两条可观察的规则。数字按拼写匹配，Key 按声明身份匹配。解码字节、重组树与检查长度使用普通规则。后端可以继续用一个常量引用表示一个原子。若直接把每个字节物化为八项 Bit 列表，每个字节会额外包含八个配对节点，输入和比较都需遍历更多结构。这是表示成本的推算，未将该方案接入自举编译器计时。

若未来开放这种表示，应先用固定字节边界复核名称查找，再选择手工重建 Key 是否合法，最后才修改常量驻留和输入输出。每一步都要复查前导零、跨实例身份、全部字节、三代自举与样例机器码。若要求保留同形树无法冒充 Key 的行为，单靠 Bit 树就无法完成这一步。

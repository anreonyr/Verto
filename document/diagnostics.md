# 失败发生在哪条规则

[问题 #32](https://github.com/anreonyr/Verto/issues/32) 中的三个输入只有两处差别。替换是否写回原位置，决定了能否推出等宽。总宽决定了等宽时能否得到整数解。

~~~sh
make diagnostics
printf '%s\n' 'Swap s[24] :: [n[8], a, b] => s{a => b, b => a}' | python3 -B tool/diagnose.py map
printf '%s\n' 'Swap s[24] :: [n[8], a, b] => (b, a)' | python3 -B tool/diagnose.py map
printf '%s\n' 'Swap s[23] :: [n[8], a, b] => s{a => b, b => a}' | python3 -B tool/diagnose.py mixed
~~~

| 输入 | 两个入口共有的事实 | 观察结果 |
|---|---|---|
| 总宽 24，交叉写回 | `n` 占 8 位，`a + b = 16`，`a = b` | `map` 给出 `a` 从位 8 开始、`b` 从位 16 开始，各占 8 位。`mixed` 生成 20 字节 |
| 总宽 24，构造 `(b, a)` | `a + b = 16` | `width-missing`。仅凭顺序无法决定分界，还需一个独立条件 |
| 总宽 23，交叉写回 | `a + b = 15`，`a = b` | `width-conflict`。没有满足这两个条件的正整数位宽 |

最后一条的主位置是 `a`（第 1 行第 22 列）。附注列出 `b`（第 25 列）、总宽 `s[23]`（第 6 列）、头部 `n[8]`（第 16 列）和两次写回（第 33、41 列）。行和字节列从 1 开始计数。去掉两次写回会丢掉等宽的依据，不能据此把 15 自动拆成 7 和 8。

## 入口和通道

`python3 -B tool/diagnose.py 入口 [文件]` 省略文件或传 `-` 时从标准输入读取。成功时标准输出只含原始结果。客体失败时保留退出状态和标准输出，说明写到标准错误。直接调用 `build/run` 仍按原约定打印统计信息。

| 入口 | 输入 | 标准输出 |
|---|---|---|
| `map`、`mixed` | 布局规则 | 有布局方案时 `map` 输出位置表，无布局方案的可执行入口仍生成机器码。`mixed` 输出机器码 |
| `interpret` | 普通源码或首字节为 0 的工程包 | [逐项展示](output.md) |
| `core` | 普通源码或工程请求 | ELF 或原有的工程协议回复 |
| `run` | 普通源码、首字节为 0 的工程包或首字节为 1 的完整构建记录 | 生成的程序实际写出的字节 |

单文件 `core` 和 `run` 直接读规则。工具自动补外部名称行，可用 `--names` 指定内容。`run` 默认给程序空输入，`--input 文件` 可传入任意字节。`run` 要求构建完成，遇到待补充的工程请求会退出并说明。`core` 仍允许调用方继续响应请求。

## 先执行，再解释失败

1. [运行器](../tool/run.c) 只在启用 `VERTO_TRACE=1` 且客体以 1 退出时读取现场。某一条子句的失败地址如果还指向下一条，执行仍然继续。末守卫与直接拒绝都把返回位置留在 `x31`。运行器在退出时读取它以及仍在栈上的观察者。读取第二项已有的字节最多 256 个，遇到尚未展开的节点立即放弃，不调用 `Open`。这条低层跟踪可含参数字节，仅供调试。
2. [Symbols](../source/Language/Compiler/source/Symbols.vt) 使用同一输入和 `Binary`、`Native`、`Measure`，恢复地址对应的规则和剩余候选序号。标签不写进普通 ELF。解释执行时还需检查 `Fallback` 正在匹配的名字和 `Serialize` 的观察位置。入口或尾调用穷尽规则报 `no-rule`，为外层匹配或结果项所要求的子调用失败报 `demand-failed`。这时外层不能改选兜底子句。
3. [Widths](../source/Language/Layout/source/Widths.vt) 只在布局入口实际停在相应的预算检查后运行。它沿用求解器的固定位置、剩余位数和传播过程。已知冲突优先报告。还有新依据可传播时，先传播再判断是否缺少条件。`map` 可以在取得位置后成功，`mixed` 还要检查结果和实际写回，工具不会替 `map` 补跑 `mixed`。
4. [Origins](../source/Language/Origins/source/Origins.vt) 从已有的工程包恢复实例、片段和导入边。它会读取工程声明，不运行用户入口或重跑生成器。Reader 在分叉展开前给每个拼写附上位置，在展开后按各分支的绑定解释它。[位置索引](../tool/locations.py) 把字节偏移换回文件、行和列，沿别名回溯到使用处。工程中的文件键只用作显示名。若同名调用无法唯一定位，`candidate` 只列出可能的位置。

`Main ~ => Fail 0` 和 `Main ~ => (65 : Fail 0)` 都可以在 `Serialize` 的第一条子句观察到 `Fail 0`。若只有 `Fail 1 => 0`，前者的根调用没有可用子句，报 `no-rule`。后者为了输出已构造的串而读取尾部，报 `demand-failed`，已验证的 65 也不会写出。运行器从 `Enter` 和 `OpenCall` 两帧下面的返回地址识别根观察。它直接返回 `Output`，尾部观察则先返回 `Share`。

`Main ~ => F 0` 配上 `F 0 => F 1` 时，`F 0` 能成功进入规则。失败现场仍能确定耗尽的规则名 F，但仅凭名字无法区分两个调用位置。此时工具指向 F 的声明，把外部调用和递归调用都标为候选。工程入口本身也有一次隐式调用，导出的规则还可能由其他实例通过别名调用。重复声明按实例和局部分组检查，写回冲突只对同一对花括号内的目标归组。

例如 `Pick Fail 0` 在 `Pick 1 => (65)` 处要求观察 `Fail 0`。若 `Fail` 只有 `Fail 1 => 0`，即使后面还有 `Pick _ => (66)`，也必须报告子计算失败。换成 `Pick 0` 则可以继续试配并返回 66。`Drop _ => (65)` 根本无需观察实参，传入无限递归的 `Loop ~` 仍能成功。

[诊断入口](../tool/diagnose.py) 缓存工具自身的地址表，校验构建记录、两个 ELF 和表内容。用户程序的符号表仅在本次失败时生成。辅助程序单次限时 120 秒，原程序仍按自身语义执行。未覆盖的失败、缺少构建记录或无法还原来源时，保留规则、地址或通用失败信息。运行器读到的寄存器和偏移取决于当前 [Runtime](../source/Language/Compiler/source/Machine/Runtime.vt)，修改调用约定时要同步复核。

## 位置需要保留到哪一步

以 `Main ~ => Pick Fail 0`、`Pick 1 => (65)`、`Pick _ => (66)` 和 `Fail 1 => 0` 为例。特化时已经能判定 `Fail 0` 没有可用行。是否会触发这次失败仍取决于 `Pick`。让 `Pick _ => (66)` 直接接收实参，程序就能正常输出 B。

| 最后一次观察 | 必须保留的对应 | 可以消去的部分 | 删错后的反例 |
|---|---|---|---|
| [候选选择](../source/Language/Compiler/source/Tree/Specialize.vt) | 原实参与按顺序到达的检查 | 已由形状确定的检查 | 失配可换行，检查实参时失败却不能再试下一行 |
| [失败出口](../source/Language/Compiler/source/Machine/Lower.vt) | 实际拒绝的规则与当前指令包 | 已知必败时的条件分支 | `Abort` 若沿用旧链接，输出尾部的调用失败会被当成字节错误 |
| [延迟调用](../source/Language/Compiler/source/Machine/Runtime.vt) | `OpenCall` 保存的要求方、`Enter` 的返回位置，以及根观察的返回位置 | 已转交的尾调用帧 | 首项和尾部都可能进入 `Serialize` 的第一行，仅凭行号不能区分 |
| [代码共享](../source/Language/Compiler/source/Tree/Share.vt) | 可能拒绝或强制打开实参的局部位置 | 同一构造结果与同一尾调用的重复代码 | 两条同形规则 F、G 可能分别失配，也可能分别要求同一个失败的实参 |
| [融合](../source/Language/Compiler/source/Index/Clauses.vt) | 完成融合的原行中，谁生产、谁索取 | 两次调用之间的中间值和帧 | `Main x => Read Produce x` 中生产者失配，应报 `Produce` 被 `Read` 要求 |
| [源码定位](../tool/locations.py) | 实例、原名、导入边及所有可能的出现位置 | 无法证明的唯一行号 | 同一规则的递归使用和外部使用可能有相同名字 |

`Reject` 在末守卫中保留指向 `Die` 的地址，单独出现时降为 `Abort`。两条路径都执行原有的跳转。`Abort` 的第一条指令和守卫的第二条指令各自把下一条指令的位置写入 `x31`。在规则区内，返回位置减四再按八字节向下对齐，恰好落在本次跳转所属的指令包。运行时的列表和元素检查有各自的返回位置。只有这两处能证明输出方要求了值。比较和投影也可能要求子项。

`FirstKey` 的空结果表示必须保留本处，单项结果提供共享候选的索引。索引可以为空。实际共享仍须比较完整的项。直接返回引用要打开它，放在有序对里的相同引用则可以保持延迟。构造和尾转交都没有本地失配出口，调用目标仍拥有自己的失败位置。

### 融合前后，谁还会观察

以 `Main x => Read Produce x` 为例。`Fill` 只有在每个生产结果都能接入消费行时才保留原行。[符号生成](../source/Language/Compiler/source/Symbols.vt) 取出原行的两个名字，把普通入口、生产者、消费者并列留在 `Label` 中。三者的有效范围不同。

| 到达的位置 | 此处还能发生什么 | 诊断所需的对应 |
|---|---|---|
| 生产者测试或拒绝 | 检查实参可能迫使子调用执行，候选也可能耗尽 | 子调用由 `Produce` 要求。若生产者本身失配，报告 `Produce` 被 `Read` 要求 |
| 直接返回引用的 `Inspect` 之后 | 生产者已选中，消费者仍要打开返回值 | 在 `GiveBack` 的地址记录 `Read`，不再携带生产者 |
| 构造结果或尾调用 | 前者不打开子项，后者把后续工作交给目标 | 只留下普通入口。即使没有第二份相同代码，两个融合名称也可以消去 |

`Share` 在调用 `InternTerm` 时已经给出了 `FirstKey` 的结果。只要得到单项索引，符号工具便取回普通入口，再沿用原来的共享规则。索引为空串的单项 `(~)` 也符合此条件。只有完全没有索引的 `~` 才保留本地位置。比如编译器自身 `Facts` 的末行降为 `GetNil` 和 `GiveBack`，两个指令包都无法触发 `Slots` 或 `Align` 的观察。

[链接器](../source/Language/Compiler/source/Image/LinkImage.vt) 的 `Measure` 逐包推进，在标签处直接给出当前地址。符号查询不需要等地址表完成再逐项反查，也不需要给字面量分配槽位。普通请求仍输出八字节小端地址和原键。内部诊断请求在输入前加字节 2，输出地址、当前规则键和要求方键。两个键各用已有的 `Escape` 编码，缺少局部要求方时第二个键为空。实例键可以含零字节。剩余候选的 255 前缀仍表示次序，不能当作物理行号。普通 ELF 不携带这些记录。

`trace_failure` 只在 `OpenCall` 留下的帧中取要求方返回位置。有效返回位置非零，零表示没有这个栈上要求方。局部融合的要求方优先于栈上的要求方。二者只要存在一个，就能确定子调用被要求。比较和投影的返回位置可以非零而没有源码名。只有运行时的两个输出返回点能证明要求方是输出。根观察仍须另查上一层返回位置。

### 一处拼写，两个观察

~~~vt
Branch
    Missing <=
        Missing
        *
~~~

第 2 行的结果被复制给两个分支。第一条规则捕获了 `Missing`，第二条规则只接受 `*`，所以同一个结果位置仍可能缺少绑定。把最后一行改为 `Missing`，两个分支就都有绑定。只在展开前扫描一遍名字，会把第 3 行的捕获也当作缺名。若在展开时按位置去重，又可能只看到第一条规则。

| 所在阶段 | 还需保留什么 | 可以消去什么 |
|---|---|---|
| [字节与词](../source/Language/Reader/source/Locations/source/Bytes.vt) | 原始字节偏移和原词。沿用 `Rows` 的分词结果，缩进由 Reader 度量，列按字节计 | 原始行中的空白、注释和字面量内部的拼写 |
| [分组与分支](../source/Language/Reader/source/Paths.vt) | 同一前缀的位置随每条路径复制，`Direct` 分别确定规则和写回的左右侧 | 分支展开后不必凭缩进或第一个箭头猜规则头 |
| [名字与绑定](../source/Language/Reader/source/Locations/source/Bindings.vt) | `Collect` 和 `Scoped` 提供声明，`Template`、`Numbered` 和 `Index` 提供本分支捕获。查找时只比较名字 | 确定本次出现的角色后可丢掉环境。重复声明保留组内对应，允许诊断列出冲突双方 |
| [布局](../source/Language/Reader/source/Locations/source/Fields.vt) | 沿用 [Layout 的分组](../source/Language/Layout/source/Locations/source/Fields.vt)，保留尺寸所在的名字、写回主体和目标 | 只查字段或写回位置时，跳过普通规则的捕获索引和求值 |
| [诊断输出](../source/Language/Reader/source/Locations/source/Report.vt) | 同一物理位置在不同规则及不同角色中的出现仍然分开 | 同一规则、位置、角色、组的重复记录可合并。输出完成后释放本次索引 |

普通编译沿用原来的 Reader，位置视图只在失败后按需重建。它不随用户程序执行，也不进入普通 ELF。没有构建输入时仍只能使用能恢复的规则名或地址。位置记录说明源码中哪些出现可以参与这次观察。若同一规则有几个可能的调用点，仅凭这些记录无法确定运行时实际走了哪一个。

### 哪些读取可以共享

以 `run` 执行失败为例。编译器交付 ELF 时，用户程序还没有运行。同一个程序可以在空输入上成功，在另一个输入上失败。此时要求编译器输出源码位置，会让成功的那次运行也承担这份工作。[输出循环](../source/Language/Compiler/source/Machine/Runtime.vt) 在写第一个字节前会检查完整列表，把位置追加在 ELF 后面也会要求它们。编译器退出后，未求值的部分随之消失。

因此成功时不请求位置。失败后，两个需要相同输入的观察者可以在同一次诊断中共用读取结果。

| 观察者 | 最后一个可以共用的位置 | 从这里分别取什么 |
|---|---|---|
| 编译后的规则名和源码位置 | `Positioned` 展开并定向的行。单文件的外部名称行已由 `ReadProgram` 消费，工程按实例保留声明路径 | `Plain` 从 `Id` 和 `Num` 取回拼写，保留声明路径给 `Collect`、`CompileAll` 和 `Arrange`。`Sites` 仍能对各条分支分别解释同一个字节位置 |
| 宽度证据和字段位置 | `LinesOf` 保存原词、原行和行首偏移 | `Ordinary` 将原词交给布局求解器。`Marked` 配上字节偏移。字面量可以提供位，不能提供字段名，两边各自分组。没有宽度证据时不展开字段位置 |
| 只需要规则名的通用拒绝 | 已知的工具标签 | 可以直接报告规则，不查询源码。需要绑定或写回位置的诊断首次访问时才建立索引 |

工程的 `Unit` 仍向 `Arrange` 提供五项。原来放源码的那一项保存了片段、声明文件和待观察的行。查公开索引只取规则头，查位置只取带偏移的行，联合查询由 `UnitRows` 和 `View` 取同一份行。分支上的同名引用可以有不同的绑定，不能在得到各自角色前合并。

`symbols` 的请求前缀 3 和 `widths` 的请求前缀 4 选择联合查询。原来的符号或宽度结果之后接一个零字节，再接位置记录。符号内部允许零字节，文本记录禁止零字节，因此从最后一个零字节分开。若文件键含制表符，位置记录无法编码，完整输出检查会拒绝整个结果。此时单独请求符号仍能报告失败的规则。两个独立查询也用作[逐字节对照](../test/test_diagnostics.py)。

### 从工程绑定回到源码

[工程组装](../source/Language/Assembly/source/Compose.vt) 按实例和名字查找绑定。[位置索引](../tool/locations.py) 使用同一对键读取 [Origins 记录](../source/Language/Origins/source/Origins.vt)。普通工程查询仍用 `D` 列出每条展开的规则头。详细查询从 Reader 取得规则头和根声明，再结合原子 `A` 和导入 `I` 的本地端确定实例绑定。导入边按远端索引，反查时沿本地别名继续，每个键至多访问一次。

| 失败处 | 应查找的差集 | 反例 |
|---|---|---|
| `Found` | 同名引用中尚未被本实例或所在组绑定的部分 | `App.Missing` 已定义，不能把它列作 `Lib` 里缺少的 `Missing` |
| `Export` | 公开承诺 `X` 中没有本地绑定的键 | `Lib` 承诺了 `Value` 却没有定义，仍要沿 `Via.Get` 和 `App.Flip` 回溯 |
| `PublicBinding` | 入口与导入远端中没有公开承诺的键 | `Lib` 有私有定义也不等于该名字已公开 |

同一实例的多个片段按 `FragmentsOf` 的次序接合，片段之间插入一个换行。规则头可以在第一个文件，分支在第二个文件。先读完整实例，再按原始片段长度分配位置，才能同时保留规则归属和实际行列。

内部诊断查询在工程包前加字节 2，在单文件或布局源码前分别加字节 3 或 4。位置记录的五个字段为角色、零起算的二进制字节偏移、组位置、规则名和拼写。空偏移表示零。角色包括规则头 `H`、根声明 `D`、组内声明 `L`、模式 `P`、尺寸 `S`、结果引用 `R`、模式引用 `T`、值 `V`、写回主体 `B` 和目标 `W`。工程声明中的字面量 `Q` 单独携带原位置、内容起止位置和相邻键的位置。这样字面量里的制表符也不会改变字段边界。

位置索引只排除能由这些记录确定的无关位置。若同一规则仍有多次使用，或多个实例都缺少同名绑定，就保留候选。验证入口为 `make test SCOPE=test/test_diagnostics.py`。

## 从 V1.2 复核种子

先确认本地历史包含 [V1.2 的提交](https://github.com/anreonyr/Verto/commit/79306cb52cc588b15b604bf4771b9647d6b960a7)。在本版仓库根目录运行以下命令，先用固定的 V1.3 源码复现当时的种子，再用当前源码编译两遍。V1.2 自身的来源见[输出规则](output.md#从-v11-复核种子)。

~~~sh
set -eu
make build/run build/supply
git show 79306cb52cc588b15b604bf4771b9647d6b960a7:tool/seed.elf > build/v12.elf
mkdir -p build/v13-src
git archive 33aa355affce96b382f798d197d9c592a0ef7ada:source | tar -x -C build/v13-src
build/supply build/v12.elf build/v13-src core build/v13.src > build/v13.elf
git show 33aa355affce96b382f798d197d9c592a0ef7ada:tool/seed.elf | cmp - build/v13.elf
build/supply build/v13.elf source core build/bridge.src > build/bridge.elf
build/supply build/bridge.elf source core build/current.src > build/current.elf
cmp build/current.elf tool/seed.elf
make verify
cmp build/current.src build/core.src
for goal in symbols origins widths; do
    sh tool/build.sh build/g3.elf "$goal" "build/replay-$goal" fresh
    cmp "build/$goal.src" "build/replay-$goal.src"
    cmp "build/$goal.elf" "build/replay-$goal.elf"
done
~~~

| 产物 | 字节 | SHA-256 |
|---|---:|---|
| V1.3 种子 | 1,270,560 | `d5e006c5b77519aa59d111321bd701027df21e29272db7321c8c5d71ecec91ef` |
| V1.3 输入 | 90,939 | `fcb6c34d0e24bbc3bb389d3b037bd071b90f5d6408f4098a6d97dc27ef83e143` |
| 当前种子及三代编译器 | 745,280 | `7e24ef19c18b782c8cafe2c452d02b33200dfb95553cf24937ac304b36289fcc` |
| 当前输入 | 101,583 | `bd5eb2d5f0774ede6b5e32ca92f38255862804241e2ddb61560dcd65d65ab934` |

[入口回归](../test/test_diagnostics.py) 同时检查退出状态、定位和原始载荷。[工程回归](../source/Language/Origins/test/test_origins.py) 覆盖按需补齐的工程记录、计算得到的声明、跨文件分叉和两次改名。三个辅助目标按需构建，常规 `all` 仍包含原有的 12 个目标。

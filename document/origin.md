# 从平铺工程重建第一版种子

[问题 #31](https://github.com/anreonyr/Verto/issues/31) 包含两项独立检查。`make origin` 从旧编译器复现本版种子。`make verify` 从仓库种子重新编译三代，并独立生成公开目标。两条路径的终点应为同一份 745,488 字节的 ELF。

## 信任起点和复核范围

第一版的历史复现从 [ba39d20](https://github.com/anreonyr/Verto/tree/ba39d2027ad39684ca8d2bede9754fa7639e9480) 的 `seed/core.elf` 开始。只信任这一份已有的 Verto 编译器二进制，大小 880,600 字节，SHA-256 为 `bfc421fb24411323608feb19a9d33f1a6d8f5be7ce16e33448eb568908778dc6`。还需要信任固定的源码、过渡步骤以及执行它们的 Git、Python、C 编译器和宿主工具。复现证明这些输入足以生成相同的字节。它不证明起点自身的来历或编译器语义正确。

使用带有下表提交的完整仓库，在本版根目录执行。`make origin` 不读取已有构建缓存。日常的三代复核可以在浅克隆中独立运行。

~~~sh
make clean
make origin
make -j2 verify
~~~

需要保留中间产物时，可用以下命令替代 `make origin`。输出目录必须尚不存在。临时源码副本会留在改写后的状态，每次实际编译所见的完整字节都保存在对应的 `.src` 中。

~~~sh
make build/run build/supply
python3 -B test/origin.py --save build/history
(cd build/history && sha256sum -c ../../test/origin.sha256)
~~~

[脚本](../test/origin.py) 固定完整提交号，解出每个版本的 `source` 子树。旧记录里的 `1327d8f`、`0b428b6` 在当前仓库中无法解析，复现用可取得且已经实测的 `5e7ef3c`、`409f98b`。#33 和 #34 的头提交也必须可读。如果本地历史缺少它们，可从原仓库取回 PR 引用并核对提交号。

~~~sh
git fetch origin refs/pull/33/head:refs/remotes/origin/pr-33 refs/pull/34/head:refs/remotes/origin/pr-34
git cat-file -e 79306cb52cc588b15b604bf4771b9647d6b960a7^{commit}
git cat-file -e 33aa355affce96b382f798d197d9c592a0ef7ada^{commit}
~~~

## 实测顺序

各行以上一行的产物为输入。第一行使用平铺种子。截至 V1.3 的历史阶段核对[完整请求与 ELF 的 29 项 SHA-256](../test/origin.sha256)，包括起点。只在最后一行构建结束后，才读取下表中八份历史种子和当前工作树种子逐字节比对。

| 产物名 | 源码和动作 | 请求字节 | ELF 字节 |
|---|---|---:|---:|
| demand | 平铺声明补齐按需装配所需的五份文件 | 69,397 | 1,023,016 |
| legacy | [8c9257d](https://github.com/anreonyr/Verto/tree/8c9257d5e8014de1a545457864437196363f66b8) 的完整工程 | 73,932 | 1,087,216 |
| prefix | 在上一版临时副本中替换两个字符编号 | 73,932 | 1,087,216 |
| keys | [f3f3147](https://github.com/anreonyr/Verto/tree/f3f314735213d0638ebee2a8271014eb6d392f0b) 的新前缀工程 | 77,312 | 1,113,784 |
| single | 在 #22 临时副本中统一规则输入与入口 | 77,415 | 1,117,184 |
| transition | 用过渡读取器编译 `5e7ef3c` | 86,389 | 1,167,024 |
| unified | 用上一步编译器再编译 [5e7ef3c](https://github.com/anreonyr/Verto/tree/5e7ef3c07b761791a6dbd9ebbbb8837c1a18fb3e) | 86,389 | 1,218,480 |
| local | 在原目录编译 [409f98b](https://github.com/anreonyr/Verto/tree/409f98b69c7bf07426d9b5609410e09bd3641ab7) 的定位规则 | 87,998 | 1,247,336 |
| grouped | [c867df5](https://github.com/anreonyr/Verto/tree/c867df5309c0ace4086af0e886ceb9d03072809c) 的成对工程地址 | 88,479 | 1,247,336 |
| empty | 在上一步源码副本中使字节 126 表示空串 | 88,492 | 1,247,536 |
| v11 | [e54b9b5](https://github.com/anreonyr/Verto/tree/e54b9b58ff1f2f17f77ff36103c6221993b7c988) 的空串版 | 87,797 | 1,232,928 |
| runtime | 用 V1.1 构建 `79306cb` 的新输出规则 | 90,456 | 1,269,216 |
| v12 | 用上一步编译器再编译 [79306cb](https://github.com/anreonyr/Verto/tree/79306cb52cc588b15b604bf4771b9647d6b960a7) | 90,456 | 1,269,344 |
| v13 | [33aa355](https://github.com/anreonyr/Verto/tree/33aa355affce96b382f798d197d9c592a0ef7ada) 的诊断版，V1.4 沿用这份种子 | 90,939 | 1,270,560 |
| bridge | 用 V1.3 编译当前源码 | 103,224 | 1,443,128 |
| current | 用过渡编译器再编译当前源码 | 103,224 | 745,488 |

### 平铺输入和前缀

平铺编译器接收首字节为 0 的完整工程包。`flat_request` 使用原有 Library 与 Compiler 声明，补齐 `Demand` 的导入、导出和所需名称。入口取自 `8c9257d` 的 Compiler，`Describe`、`Paths`、`Visit`、`Supply` 取自该版 Assembly。其他片段仍取自平铺版本。生成的 `demand` 已能从首字节为 1 的请求开始逐批索取文件。

旧读取器把 ASCII 39、96 当成匹配、声明前缀。直接读 #22 的实际请求时，前 4,198 字节的工程声明仍能推进。第一个语义变化在 `Exact/Compare.vt` 第 12 行，`?No` 被当成可捕获名称。首次导致拒绝的是 `Reader/Paths.vt` 第 29 行 `?No ?No ts` 中的第二个 `?No`，重复绑定发生在第 9 列。

在固定的 `keys.src` 中，保留前 17,937 字节，只把后面的 `?` 换回字节 39，旧版仍可生成 ELF，但结果已改变。再保留一个字节就会失败。把整包的匹配前缀还原，旧版能生成完全相同的 #22 ELF。这个替换仅用于反例。正式路径在 `legacy` 源码的 `Lex.vt` 中把 39、96 改成 63、33。`prefix` 从此使用 `?`、`!`，旧字符不再具有前缀含义。两套拼写均用独立的小程序做正反对照。

### 从参数列表到单串

旧脚本最后可直接复现的提交为 [f5a978b](https://github.com/anreonyr/Verto/commit/f5a978b64c3d130725e3e02e160b005e4d5a2fe9)。实测 ELF 1,112,880 字节，SHA-256 为 `2a025e54ffa58760675850f801fba29eb550c8b443a2ef39a0f140b06867ff03`。紧随其后的 [a3c203e](https://github.com/anreonyr/Verto/commit/a3c203e751572b6a520af10a294f29ae1ef38d55) 仍会请求 `Compiler/Project.vt`，收到声明后退出 1。仅将该声明的 `CompilerImports (())` 还原为 `CompilerImports ()` 就能恢复依赖请求。这两个提交用于定位断点，不参与上表构建。

~~~verto
Main () => F(())
F () => (1)
F (()) => (2)
~~~

旧版把紧贴的括号当成参数列表，本例输出 `01`。单串版把 `(())` 整体传给 `F`，输出 `02`。这也解释了为什么能读取 `Build.vt`，却无法求得依赖声明。在实际使用的 `5e7ef3c` 中还需同步改变 `Sources`、`Imports`、`Vocabulary` 和递归的 `From`。回退这些形状，旧读取器就能请求与过渡版相同的五个直接依赖。

`single_input` 只在 #22 的临时副本中改动七个文件。

1. `Lex`、`Group` 保留括号分组和嵌套调用，`Scope` 在展开前标记出现位置，取出唯一模式。`Pattern` 将调用剩余部分还原为一个输入。
2. `Describe` 和 `Visit` 为工程声明传入空串。`Runtime` 的 `Begin` 直接交付输入，保持指令数和后续地址不变。
3. 第一遍用这个过渡编译器装入新源码。第二遍由新后端生成同一份源码，消去旧后端的影响。两份 `.src` 完全相同，两份 ELF 不同。

### 局部地址、空串与输出

`unified` 直接读 `c867df5` 的 `Build.vt` 会在取得第一个依赖前失败。`local` 读同一文件能请求 `Language/Compiler/Project.vt`。[局部定位](placement.md#升级顺序)改变了文件键，`local` 和 `grouped` 两份 ELF 逐字节相同。

下一次断点同样在 `Build.vt`。旧版把 `~` 当成名称，`Choice (selector)` 的右侧出现未绑定的 `~`。只改这一处，便恢复第一条请求。`empty` 同时读得懂 `()` 和 `~`，从 V1.1 开始空串只写作 `~`。从 `c867df5` 单独复核的入口和起始摘要见[空串迁移](empty.md#从旧种子重建)。它使用 #29 的 `0f16692`，与合并点 `e54b9b5` 的完整 Core 请求和种子相同。

[字节输出](output.md#从-v11-复核种子)改变了生成的运行时，需要两遍。第一遍得到能生成新运行时的编译器，第二遍把新运行时放进编译器自身。[诊断版](diagnostics.md#从-v12-复核种子)只需一遍。V1.3 的 SHA-256 为 `d5e006c5b77519aa59d111321bd701027df21e29272db7321c8c5d71ecec91ef`。

本版修改了特化与失败出口。第一次编译得到含有新规则、代码仍由旧版生成的过渡编译器。第二次使用新规则生成自身，结果与 [generations.sha256](../test/proof/generations.sha256) 所列种子和三代编译器一致。两次编译读取的源文件及次序一致。

## 独立复现与历史记录

上述 16 份 Core 构建输入没有需要外部生成器回答的请求。公开目标另行验证。[重放检查](../test/replay.py) 比对两次独立构建的完整输入和 ELF，再把第三代 `lift`、`link` 作为独立程序运行。

| 消费者 | 依次交给生成器的文件 | 生成片段 |
|---|---|---|
| search、final、pairs、audit | symbols、ISA.vt、Sub.vt | `lift` 输出 24 字节的 Catalog.vt |
| map、mixed | Binary32.vt | `link` 输出 4,534 字节的 Library.vt |

生成器输出必须等于各自请求中的原始字节。`make verify` 还逐项复核三代输入和 ELF、12 个公开目标、指令目录及布局样例。当前检查的完整范围见[工程自举与验证](modules.md#如何复核整棵源码树)。

`ba39d20` 之前的种子与旧工具只保留[历史记录](verification.md)。未承诺从任意提交直接跨越语法变化，也未把实验分支列为发行路径。

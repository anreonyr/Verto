# 测试跟随它所验证的行为

判断归属时先问，假如这条断言失败，谁有权修复它？例如 [Addi 的编码测试](../source/RV64I/Addi/test/test_encoding.py) 会用到编译器、LLVM 和 Unicorn，最终约束的是 Addi 输出的指令。测试随 Addi 移动。比较编译器和解释器的 [Form 测试](../test/test_form.py) 则约束两者约定的共同语义，放在它们共同的仓库层。

## 从一个工程开始

`make test-rules` 单独跑语法、邻接关系、外层观察和求值器内部上下文。四项用于快速复核这条路径。全量发现继续包含所有历史测试。

[Addi](../source/RV64I/Addi) 的 `Project.vt` 决定有哪些规则共同匹配。`source/` 放片段，`test/` 放检查和它们的输入。测试脚本不参与工程编译，也无需在工程声明里登记。没有本地测试或文档的工程可以省略相应目录。

~~~sh
make test SCOPE=RV64I/Addi
make test-rules
make test SCOPE=Examples/Reverse
python3 -B test/run.py --list source/Language/Layout
make test SCOPE=source/Language/Layout/test/test_triple.py
make test SCOPE=source/Language/Assembly
make test SCOPE=Language/Layout/Export
make test
make -j2 verify
~~~

| 选择 | 边界 |
|---|---|
| `make test SCOPE=source/RV64I/Addi` | Addi 的直接测试和子工程的测试 |
| `make test SCOPE=Language/Layout/Export` | 与 `make test SCOPE=source/Language/Layout/source/Export` 选中同一子树 |
| `make test SCOPE=source/RV64I/Addi/test` | 只跑这个目录里的测试文件 |
| `make test SCOPE=source/RV64I/Addi/test/test_encoding.py` | 只跑该文件 |
| `make test SCOPE=source` | 全部子工程，不含顶层联合检查 |
| `make test SCOPE=test` | 只跑仓库层的联合检查 |
| `make test SCOPE=Examples` | 只枚举这一分类下的真实工程 |
| `make test SCOPE=Examples/Reverse` | 与 `source/Examples/Reverse` 指向相同的工程 |
| `make smoke` | 递归选择各工程的 `test_smoke.py` |
| `make test` | 仓库和所有子工程，按实际调用构建 |
| `make verify` | 全量测试、三代自举、从空输入独立重建、历史摘要 |

[发现规则](../test/run.py)先取当前层 `test/test_*.py`，再进入 `source/`。没有标记的分类目录继续向下枚举，有 `Project.vt` 的目录才接纳本地测试并递归进入其源码目录。文件名排序使发现顺序稳定。并行执行时，各文件可能按不同顺序完成。每个文件在自己的目录里用独立 Python 进程运行。普通辅助文件、样例、假工程和符号链接指向的子目录不参加递归。选择空范围或某项检查失败，命令返回非零。

**测试沿目录归属递归，编译沿导入依赖递归。** 测试 Addi 需要编译它导入的规则，但不会因此触发 Reader 自己的测试。编译器和测试运行器按相同的标记区分分类目录和工程，详见[物理嵌套](project.md)。例如选择 `Language/Layout` 会运行自身及子工程 Export 的检查。只选 `Language/Layout/Export` 时只构建 `link`。测试针对物理工程执行一次，验证多实例行为时由该测试显式构造对应绑定。

## 实际归属和直接依赖

下表中的目标是检查直接使用的产物。每个目标再由 [Build.vt](../source/Build.vt) 和各自的声明解析依赖。表格用于阅读，运行器不读取表格。

| 归属 | 检查 | 使用的输入或目标 |
|---|---|---|
| [Addi](../source/RV64I/Addi/test) | 指令文本、状态替换、非法输入、寄存器及 PC | `addi`，LLVM 和 Unicorn 独立核对 |
| [Assembly](../source/Language/Assembly/test) | 完整包的导入、导出、可见性和循环 | `core`、`interpret` |
| Assembly | 同源多实例、[物理嵌套](../source/Language/Assembly/test/test_nested.py)、按需供给、生成顺序及拒绝路径 | 种子与临时源码树，无需构建 Layout 或 Choice |
| [Choice](../source/RV64I/Choice/test) | 两种观察边界的最短路径、操作目录、指令对、选择器子集 | 分别请求 `search` 与 `final`、`audit`、`pairs`、`onlyAdd` 与 `onlySub` |
| [Compiler](../source/Language/Compiler/test) | 结构、拼接、更新、ABI、流式比较、投影解构与失败输出 | `core`、`interpret` 和本地样例 |
| [Evaluator](../source/Language/Evaluator/test) | 左邻顺序、精确范围、取用与保留 | `core` 与求值器私有规则 |
| [Exact](../source/Library/Exact/test) | 树边界、槽数和 36 种分组等价 | `core` 与自己的比较规则 |
| [Export](../source/Language/Layout/source/Export/test) | 从任意首条规则推导导出名称 | `link` |
| [Layout](../source/Language/Layout/test) | 字段、分支、循环、字面量、访存、重划、三元同一性 | `mixed`，实际调用时才编译所需示例 |
| Layout | 位置表、投影、组合与入口选择 | 额外使用 `map` |
| Layout | 比较实际生成的浮点库与独立导出结果 | `mixed`、`link` |
| [Position](../source/Examples/Position/test) | 内容相同且位置不同，非法写回 | `position`、`core` |
| [Reverse](../source/Examples/Reverse/test) | 反转结果、四个物理文件键与完整记录重放 | `reverse` 和种子 |
| [Sequence](../source/Library/Sequence/test) | 以临时调用方验证五个导出 | 种子、真实声明与源码，Python 计算预期字节 |
| [仓库](../test) | Form 对照、两个入口共用规则、源码记法、测试发现自身 | 分别使用 `core` 与 `interpret`、`core` 与 `mixed`、静态源码、隔离目录 |

共享辅助模块与测试分开。跨引擎对照放在 [compare_core.py](../test/compare_core.py)，私有求值规则的装配放在 [evaluator.py](../test/evaluator.py)。[工程包](../source/Language/Assembly/test/packets.py)、[指令](../source/RV64I/Choice/test/instructions.py)和[操作目录](../source/RV64I/Choice/test/catalog.py)的辅助代码留在各自工程。

[test_space.py](../test/test_space.py) 用显式三项串检查空间信息、分组与缺失项。[test_selector.py](../test/test_selector.py) 把布局生成的规则交给 Core 求值器。[test_context.py](../test/test_context.py) 则用相同的规则分别检查显式描述与布局投影，涉及 `core`、`interpret` 和 `mixed`。这些跨工程检查放在仓库根测试目录。

例如 [三元比较](../source/Language/Layout/test/test_triple.py) 只运行 `mixed`，因此归入 Layout。原来两个逐字相同的 LLVM 适配器合并为[一份](../test/llvm_check.py)。Layout 专用的访存与寄存器检查仍由 [check_cpu.py](../source/Language/Layout/test/check_cpu.py) 管理。

### 如何在 Layout 中选择检查

[Layout 的测试](../source/Language/Layout/test)共享访存与执行辅助函数。构造样例时按名字读取源码，单项测试不预先生成 75 个二进制文件。完整重放才比较两代的所有样例。下表是运行入口的索引，名称省略了文件前缀 `test_` 和扩展名。例如 `make test SCOPE=source/Language/Layout/test/test_triple.py` 直接选择 `test_triple.py`。

| 名称 | 断言依据 |
|---|---|
| `selection`、`export` | 核对实际输入记录中的互斥入口、字节拼接顺序和导出结果 |
| `layout`、`projection`、`composition` | 用区间表对照位置、宽度、对齐、拼接和重新划分 |
| `substitution` | 检查逻辑起点、重划、尾串、投影宽度以及相交写入的拒绝路径 |
| `tree`、`keys`、`image` | 由原始输入和位位置计算组边界、不同布局间的复制、交换和原值读取 |
| `grain`、`content` | 记录实际访存地址及读写宽度，对照期望值与写回范围 |
| `identity`、`probe_content`、`triple` | 排列多个实参，分别检查共同 Form、保留的对象、三元同一性 |
| `branch`、`loop` | 检查分支与扫描，包括紧邻不可访问页的输入 |
| `form`、`literals`、`syntax` | 用精确有理数或逐位参考值检查常量、字面量匹配和语法边界 |
| `smoke`、`verify` | 快速核对参考机器码与历史样例，或运行整组字段、指令和样例检查 |

## 写一个测试

在对应工程的 `test/` 下增加一个 `test_*.py`。例如下面的检查以 Python 字节序列作为独立参考。

~~~python
from support import execute, target

for data in (b'', b'abcd', b'\x00\xff'):
    assert execute(target('reverse'), data) == data[::-1]
~~~

[公共辅助函数](../test/support.py)只接收要运行的目标名。在同一轮检查中，第一次请求某个目标的进程取得该目标的锁。成功后才写入本轮标记，其他进程随后直接使用结果。不同目标可同时构建。完整验证已经构建公开目标，测试专用目标仍按需构建。[发现回归](../test/test_discovery.py)覆盖并发共享、缓存损坏、输入替换和失败传递。

输入生成、断言、枚举与预期计算保留在 Python 中。需要验证语法、生成器或模块边界时，才把相应的 Verto 文本作为被测输入。不要为测试增加特殊语法或专用工程声明。构建只需宿主 C 工具和种子。测试还需要 Python 3.9 以上，完整运行另需 Unicorn 2.1.4 和 LLVM 19。

## 跨次复用

以 `reverse` 为例。第一次构建时，编译器发出四个文件请求，依次取得 Reverse 和 Sequence 的声明、Sequence 的 Operations.vt、Reverse 的 Main.vt。连同目标名和 Build.vt，这些内容已经完整记录在 `reverse.src`。如果编译器和执行环境相同，下一次请求只由此前的答案决定。逐个复核旧答案就能判断这次是否还会走同一条路径。某个声明一旦改变，必须让编译器重新发现依赖，不能沿用旧清单。

[构建脚本](../tool/build.sh)在 `build/cache/` 保存每个目标最近的输入、ELF 和校验记录。先检查编译器、运行器、供给程序、构建脚本和产物对，再由 [supply](../tool/supply.c) 经原有加载函数重新读入物理文件。文件修改时间不参与判断。删除祖先标记或用符号链接替换文件都会使原来的读取失效。生成槽 `@/` 的结果已经包含在受校验的记录中。生成器的源码和实际参数来源也在同一份记录里，[嵌套生成测试](../source/Language/Assembly/test/test_demand.py)分别修改两者来检验失效。

[批量构建](../tool/series.sh)每次重新询问当前编译器的 `all`。目标各自有独立的临时目录和输出文件。启动并发任务前检查重名和保留名，待全部完成后按原始清单比较结果。单个目标内部的生成顺序仍由 Verto 决定。

[测试记录](../test/impact.py)把成功运行的 Python 文件关联到实际调用的 `target()`、对应的 ELF 和完整输入。它还记录 Python 打开的仓库文件和枚举过的目录。比如改动 Addi 的测试样例会使读过该样例的检查重跑，即使 addi 本身没有改变。历史结果只对当前工具和记录的宿主版本有效。缺记录、记录损坏、没有使用目标、请求了公开清单之外的目标或前次执行失败时都重新运行。每次重新发现测试，所以新文件不会被旧记录漏掉。详见[隔离回归](../test/test_impact.py)。

| 入口 | 第一代公开目标 | Python 检查 | 自举与复现 |
|---|---|---|---|
| `make test` 或指定范围 | 按需复核 | 选中范围全部执行 | 无 |
| `make affected` | 复核全部公开目标 | 只复用输入相同的成功结果 | 无 |
| `make ci` | 复核全部公开目标 | 同上 | 三代全新，第三代独立重建全部公开目标 |
| `make verify` | 全部重建 | 全部执行 | 同上 |

[工作流](../.github/workflows/verify.yml)对 PR 使用 `ci`，对主分支使用 `verify`。两者均核对三代编译器和三份输入、每个公开目标的输入与 ELF、操作目录、全部布局样例和历史摘要。只允许仓库根 README.md 与 document/ 下的 Markdown 变更跳过验证。完整差异不可用时执行验证。清除本地缓存用 `make clean`。

Python 的文件观察覆盖当前测试入口。直接由外部进程读取的任意文件、网络和未记录的环境变量没有通用的追踪机制。新增这类测试时应通过 Python 读取输入并传给子进程，或让该检查每次都执行。完整验证不依赖历史观察。

## 兼容与复核

分类目录保留在物理地址中。原先的 `make test-reverse` 和 `make test-position` 改用 `make test SCOPE=Examples/Reverse` 和 `make test SCOPE=Examples/Position`。也可以用 `make test SCOPE=Examples` 运行两项。

`make test-core`、`make test-rules`、`make test-project` 和 `make test-native` 保留为常用组合。选择单个工程时请写完整的物理地址，例如 `make test SCOPE=Language/Layout`。选择一个文件时请写检出路径，例如 `make test SCOPE=source/Language/Layout/test/test_identity.py`。历史种子复核依赖 Git 对象，单独执行 `python3 test/origin.py`，详见[自举与验证](modules.md)。

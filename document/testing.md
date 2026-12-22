# 测试跟随它所验证的行为

判断归属时先问，假如这条断言失败，谁有权修复它？例如 [Addi 的编码测试](../source/Addi/test/test_encoding.py) 会用到编译器、LLVM 和 Unicorn，最终约束的是 Addi 输出的指令。测试随 Addi 移动。比较编译器和解释器的 [Form 测试](../test/test_form.py) 则约束两者约定的共同语义，放在它们共同的仓库层。

## 从一个工程开始

[Addi](../source/Addi) 的 `Project.vt` 决定有哪些规则共同匹配。`source/` 放片段，`test/` 放检查和它们的输入。测试脚本不参与工程编译，也无需在工程声明里登记。没有本地测试或文档的工程可以省略相应目录。

~~~sh
make test-addi
python3 -B test/run.py --list source/Layout
make test SCOPE=source/Layout/test/test_triple.py
make test SCOPE=source/Assembly
make test SCOPE=Layout/Export
make test
make -j2 verify
~~~

| 选择 | 边界 |
|---|---|
| `make test SCOPE=source/Addi` | Addi 的直接测试和子工程的测试 |
| `make test SCOPE=Layout/Export` | 与 `make test SCOPE=source/Layout/source/Export` 选中同一子树 |
| `make test SCOPE=source/Addi/test` | 只跑这个目录里的测试文件 |
| `make test SCOPE=source/Addi/test/test_encoding.py` | 只跑该文件 |
| `make test SCOPE=source` | 全部子工程，不含顶层联合检查 |
| `make test SCOPE=test` | 只跑仓库层的联合检查 |
| `make smoke` | 递归选择各工程的 `test_smoke.py` |
| `make test` | 仓库和所有子工程，按实际调用构建 |
| `make verify` | 全量测试、三代自举、从空输入独立重建、历史摘要 |

[发现规则](../test/run.py)先取当前层 `test/test_*.py`，再沿 `source/子工程/Project.vt` 进入下一层，重复同一过程。文件名排序使运行顺序稳定。每个文件在自己的目录里用独立 Python 进程运行。普通辅助文件、样例、假工程和符号链接指向的子目录不参加递归。选择空范围或某项检查失败，命令返回非零。

**测试沿目录归属递归，编译沿导入依赖递归。** 测试 Addi 需要编译它导入的规则，但不会因此触发 Reader 自己的测试。编译器和测试运行器对每一级都检查同一份 Project.vt，详见[物理嵌套](project.md)。例如 Layout 递归运行自身的 20 项检查和子工程 Export 的 1 项检查。只选 Layout/Export 时只构建 link。测试针对物理工程执行一次，验证多实例行为时由该测试显式构造对应绑定。

## 实际归属和直接依赖

下表中的目标是检查直接使用的产物。每个目标再由 [Build.vt](../source/Build.vt) 和各自的声明解析依赖。表格用于阅读，运行器不读取表格。

| 归属 | 检查 | 使用的输入或目标 |
|---|---|---|
| [Addi](../source/Addi/test) | 指令文本、状态替换、非法输入、寄存器及 PC | `addi`，LLVM 和 Unicorn 独立核对 |
| [Assembly](../source/Assembly/test) | 完整包的导入、导出、可见性和循环 | `core`、`interpret` |
| Assembly | 同源多实例、[物理嵌套](../source/Assembly/test/test_nested.py)、按需供给、生成顺序及拒绝路径 | 种子与临时源码树，无需构建 Layout 或 Choice |
| [Choice](../source/Choice/test) | 两种观察边界的最短路径、操作目录、指令对、选择器子集 | 分别请求 `search` 与 `final`、`audit`、`pairs`、`onlyAdd` 与 `onlySub` |
| [Compiler](../source/Compiler/test) | 结构、拼接、更新、ABI、流式比较、失败输出 | `core` 和本地样例 |
| [Exact](../source/Exact/test) | 树边界、槽数和 36 种分组等价 | `core` 与自己的比较规则 |
| [Export](../source/Layout/source/Export/test) | 从任意首条规则推导导出名称 | `link` |
| [Layout](../source/Layout/test) | 字段、分支、循环、字面量、访存、重划、三元同一性 | `mixed`，实际调用时才编译所需示例 |
| Layout | 位置表、投影、组合与入口选择 | 额外使用 `map` |
| Layout | 比较实际生成的浮点库与独立导出结果 | `mixed`、`link` |
| [Position](../source/Position/test) | 内容相同且位置不同，非法写回 | `position`、`core` |
| [Reverse](../source/Reverse/test) | 反转结果、四个逻辑键与完整记录重放 | `reverse` 和种子 |
| [Sequence](../source/Sequence/test) | 以临时调用方验证五个导出 | 种子、真实声明与源码，Python 计算预期字节 |
| [仓库](../test) | Form 对照、两个入口共用规则、源码记法、测试发现自身 | 分别使用 `core` 与 `interpret`、`core` 与 `mixed`、静态源码、隔离目录 |

例如 [三元比较](../source/Layout/test/test_triple.py) 只运行 `mixed`，因此归入 Layout。原来两个逐字相同的 LLVM 适配器合并为[一份](../test/llvm_check.py)。Layout 专用的访存与寄存器检查仍由 [check_cpu.py](../source/Layout/test/check_cpu.py) 管理。

### 如何在 Layout 的 20 项检查中选一项

[Layout 的测试](../source/Layout/test)共享访存与执行辅助函数。构造样例时按名字读取源码，单项测试不预先生成 75 个二进制文件。完整重放才比较两代的所有样例。下表是运行入口的索引，名称省略了文件前缀 `test_` 和扩展名。例如 `make test-layout-triple` 直接选择 `test_triple.py`。

| 名称 | 断言依据 |
|---|---|
| `selection`、`export` | 核对实际输入记录中的互斥入口、字节拼接顺序和导出结果 |
| `layout`、`projection`、`composition` | 用区间表对照位置、宽度、对齐、拼接和重新划分 |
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

[公共辅助函数](../test/support.py)只接收要运行的目标名。第一次使用时从种子发起一次构建，成功后才在本次运行的临时目录中做记录。下一次运行不信任上一次遗留的 ELF。完整验证已先构建公开目标，因而能在本轮直接复用它们。额外的测试专用目标仍按需构建。[发现回归](../test/test_discovery.py)在临时目录内验证嵌套选择、共享构建、重新求值和失败传递。

输入生成、断言、枚举与预期计算保留在 Python 中。需要验证语法、生成器或模块边界时，才把相应的 Verto 文本作为被测输入。不要为测试增加特殊语法或专用工程声明。构建只需宿主 C 工具和种子。测试还需要 Python 3.9 以上，完整运行另需 Unicorn 2.1.4 和 LLVM 19。

## 兼容与复核

原有 `make test-core`、`test-project`、`test-native` 保留为常用组合，`test-layout-check_identity` 等旧选择也可用。新增工程不需要修改这些快捷入口。历史种子复核依赖 Git 对象，单独执行 `python3 test/origin.py`，详见[自举与验证](modules.md)。

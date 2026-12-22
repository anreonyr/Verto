# 工程自举与验证

## 用仓库内的种子重建

~~~sh
make clean
make selfhost
sha256sum --quiet -c test/proof/generations.sha256
~~~

从 `tool/seed.elf` 开始，分别用上一代处理 [Build.vt](../source/Build.vt) 的 `core` 目标。每代都从空记录读取工程。编译器和三代结果的 SHA-256 均为 `e22fad60516ccf8108e3aa94c8ee57294091348286dd1c6a547823a93940e2c6`，三份完整输入也相同。

[Compiler](../source/Compiler/Project.vt) 导入 [Assembly](../source/Assembly/Project.vt) 提供的 `Demand` 和 `Project`。[Assembly](../source/Assembly/source/Visit.vt) 用 [Evaluator](../source/Evaluator/source/Evaluate.vt) 的 `ReadRun` 解释工程声明，得到一组按实例绑定的规则，再交给编译器。编译器重建自己时，由上一代执行这些步骤，不需要宿主预先列出库文件。

## 从改造前的编译器复核种子

需要本地 Git 历史含有 [ba39d20](https://github.com/anreonyr/Verto/commit/ba39d2027ad39684ca8d2bede9754fa7639e9480)。在这次迁移对应的源码版本运行下列命令。

~~~sh
make build/run build/supply
python3 test/origin.py
~~~

[复核脚本](../test/origin.py) 直接读取旧提交的种子、声明和片段。在旧声明中接入新的编译器入口和 Describe、Paths、Visit、Supply 片段，扩充所需导入、导出和共享原子。旧种子用完整包生成一个能处理新请求的中间编译器。中间编译器按需构建当前 `core`，结果与仓库种子逐字节比较。脚本只负责这一次历史过渡，日常构建与验证都不依赖 Git 或旧描述。

## 如何复核整棵源码树

~~~sh
make clean
make -j2 verify
for manifest in test/proof/*.sha256; do sha256sum --quiet -c "$manifest"; done
~~~

| 证据 | 内容 |
|---|---|
| [generations](../test/proof/generations.sha256) | 种子及三代编译器 |
| [inputs](../test/proof/inputs.sha256) | 目标脚本、四份完整请求及关键输入 |
| [targets](../test/proof/targets.sha256) | 公开程序、编译器及种子 |
| [programs](../test/proof/programs.sha256) | 75 个布局样例，沿用上版摘要 |
| [baseline](../test/proof/baseline.sha256) | 64 个历史样例，沿用上版摘要 |

第三代独立执行 `all` 列举的 12 个目标并核对每个目标的完整记录和 ELF。生成的 Library 和 Catalog 包含在这些记录里。[重放测试](../test/replay.py) 还运行新的 audit 和 mixed，分别核对操作目录和全部布局样例，并把两代一致的样例写到 `build/layout/` 供摘要复核。

[测试组织](testing.md)说明了各检查的归属和独立运行方式。引入递归地址后，编译器和解释器包含新的装配规则。与平铺版相比，另外 11 个公开目标的 ELF 保持一致。完整输入包含 Build.vt、工程地址和生成结果，相关摘要随源码变更。旧记录应交给当时的种子重放。

与 ba39d20 对照，reverse、position、link、lift、map、mixed 的 ELF 不变。core 和 interpret 包含新的装配代码。Sequence 以前总带上 Exact 的树比较规则，现在 Reader 单独导入 Exact。Addi 和 Choice 的规则排列随之变化。把旧描述中的 Exact 拆出并放到 Reader 之前，并把选择器按同样顺序拆成文件，就能复现 addi、audit、final、search、pairs 的新 ELF。指令行为另由独立编码与执行测试检查。

构建仅需 C 工具和仓库种子。验证还需 Python、Unicorn 与 LLVM。以此次运行器统计为例，最后一轮 core 输入 69,895 字节，map 的堆占用约 3.27 GiB。批量构建默认只用一个工作进程。设置 `BUILD_JOBS` 可以让不同目标同时求值，`TEST_JOBS` 控制并行测试文件数。单独开发一个程序时，直接运行 `make build/目标.elf`。

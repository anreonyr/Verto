# 语法与执行实验

当前编译器的读取顺序见[按需执行](observed.md)。要复现工程装配实验，请先完整克隆仓库，在根目录运行 `python3 -B document/experiment/resume/run.py`。它从 `requests` 取得基线、引导脚本和回归测试，在临时目录生成实验工程。

[编译器 r6](compiler-r6/README.md) 用 v2 的 Cell 和普通规则描述运行时。可以从[分配与回收](compiler-r6/docs/Runtime.md)追到目标指令，也可以进入 `document/experiment/compiler-r6`，运行 `sh release/rebuild.sh` 从历史种子重建发行版。完整验收命令见[复现说明](compiler-r6/docs/Verification.md)。

[Linux x86-64 编译器](compiler-linux-x64/README.md) 生成静态位置无关的 ELF64。进入该目录运行 `./verify.sh` 验证发行版，运行 `make` 从模块原生自举。Linux 和 Windows 共同使用 [x86-64 指令编码和程序生成规则](compiler-x64/README.md)。

[Windows x86-64 编译器](compiler-windows-x64/README.md) 复用 r6 的前端、Core 和运行时，生成 PE32+ 控制台程序。在该目录的 Windows 命令提示符中运行 `verify.cmd`，即可从单文件源码重建并比较各代 EXE。

第 1 至 6 轮和第 8 轮已归档。下表链接到合并 #25 时的记录。离线复查时，在完整克隆中运行 `git worktree add --detach ../verto-history 904927f` 即可取得当时的源码和数据。

| 顺序 | 记录 | 主要问题 |
|---|---|---|
| 1 | [单串规则](https://github.com/anreonyr/Verto/blob/904927f9a31f4f30df4148b45f0d3f4185863377/document/experiment/one-tree.md) | 调用需要独立的参数列表吗 |
| 2 | [串首匹配](https://github.com/anreonyr/Verto/blob/904927f9a31f4f30df4148b45f0d3f4185863377/document/experiment/head-tree.md) | 如何把规则名纳入普通模式 |
| 3 | [出现位置](https://github.com/anreonyr/Verto/blob/904927f9a31f4f30df4148b45f0d3f4185863377/document/experiment/context.md) | 同一个词什么时候作为数据出现 |
| 4 | [语法规则](https://github.com/anreonyr/Verto/blob/904927f9a31f4f30df4148b45f0d3f4185863377/document/experiment/grammar.md) | 哪些约束能在读取时用 Verto 自身表达 |
| 5 | [子串与左邻](https://github.com/anreonyr/Verto/blob/904927f9a31f4f30df4148b45f0d3f4185863377/document/experiment/neighbours.md) | 如何让左邻参与匹配且只替换当前出现 |
| 6 | [局部替换](https://github.com/anreonyr/Verto/blob/904927f9a31f4f30df4148b45f0d3f4185863377/document/experiment/local-rewrite.md) | 怎样保留更远的上下文，避免独立的恢复步骤 |
| 7 | [按需执行](observed.md) | 外层模式需要实际读取哪些子串 |
| 8 | [工程身份](https://github.com/anreonyr/Verto/blob/904927f9a31f4f30df4148b45f0d3f4185863377/document/experiment/provision/README.md) | 提供者如何自行声明身份，并让使用者只依赖逻辑名称 |
| 9 | [工程请求](requests/README.md) | 哪些边界必须一直保留到片段和身份分别匹配完毕 |
| 10 | [原位续算](resume/README.md) | 如何在缺失文件的出现处继续求值，并保留已完成的部分 |

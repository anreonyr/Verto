# 从求解关系到改写规则自身

这里保留了 [R5](https://github.com/anreonyr/Verto/pull/22) 之后的三组实验。[推导记录](https://github.com/anreonyr/Verto/pull/23)讨论为什么停在这里。可以先运行最后一个反例，再从想追问的地方读源码。

~~~sh
python3 -B experiment/local/naive.py
python3 -B experiment/run.py demo
~~~

第一条只需 Python。第二条从仓库根目录编译全部实验并依次演示。需要 Python 3.9 或更新版本，以及[仓库构建环境](../README.md#先运行一个程序)。校验另需支持 C++17 的 `c++`，请开启 Python 断言。仅在可信的源码、输入和本地快照上运行。

要直接运行自己写的 Verto 程序，可以把下面的文件名换成一份含有 `Main ()` 的源码。示例先复制一对，再跨两个出现交换元素，依次输出 8、8、7、7。

~~~sh
build/run build/experiment/forward.elf < experiment/relation/Cross.vt
~~~

| 问题 | 从哪里开始 | 能观察到什么 |
|---|---|---|
| 已知结果，能否找回输入 | [关系求解](relation/README.md) · [Add.vt](relation/Add.vt) | 给出 `[1,2,3]`，同一套规则找出四组输入。纯展开还留有未决分支，可证明的长度等式能排除它。 |
| 串能否改写读自己的方式 | [自指](reflection/README.md) · [Rules.vt](reflection/Rules.vt) | 四行规则组成 W。用 W 改写 W，只改变第二行。同一个 L 操作改为取右侧。 |
| 执行改写的程序能否也写成串 | [局部归约](local/README.md) · [Local.vt](local/Local.vt) | 将上一个实验的 [Rewrite.vt](reflection/Rewrite.vt) 编成空和配对。在同一套三条规则下，直接归约和再套一层归约程序都得到同一个新规则表。 |

前一组考察部分信息下的求解，后两组共用源码和输入。它们没有串成一条通用编译流水线。尤其是最后一组只编译线性纯树子集，不能据此删去正式编译器中的其他语义。

## 复现

~~~sh
python3 -B experiment/run.py check
python3 -B experiment/run.py check --full --generations
~~~

- 每条命令都会从源码构建。只需构建时使用 `build`。各组的说明给出了单独运行的命令。
- `check` 对照关系求解、路径操作、自改写和不同归约次序。`--full` 再用原生编译器对照 17 个闭合执行用例和 136 个关系求解用例，直接用 Verto 执行完整自改写的归约，并让编成串的归约程序处理同一输入。这一步可能需要几分钟。
- 默认使用已有的 `tool/seed.elf`。`--generations` 先运行 `make selfhost`，再分别用 `core`、`g2` 和 `g3` 构建十个实验 ELF，逐个比较全部字节。

[运行脚本](run.py) 在临时目录中用独立的 [Build.vt](Build.vt) 选择工程，复用仓库的 Reader 和 Interpreter 等工程。只有 `forward` 把 Evaluator 端口绑定到实验实现。实验产物写入 `build/experiment/`，用 `make clean` 一并清理。默认构建、正式 Evaluator、自举种子和目标清单保持原样。仓库原有的 `make verify` 不会自动执行这里的检查。

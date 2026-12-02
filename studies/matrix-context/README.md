# 用自己的账本复核毛利率公式

同一家店的同一笔销售，日期可以取自销售表，也可以取自日期表。这个命令读取第 07 题的锁定账本，把一条公式分别放进门店每日、门店小计与公司总计。每个坐标既有真实分组查询的观察，也有同字段单格查询的对照。可直接查看公开工程账本的九个坐标。[三家门店的逐格报告](example/report.md)

## 先用归档试一次

在项目根目录运行，使用 Python 3.11 或更新版本。回放只需 Python 标准库。

```console
python matrix.py replay studies/matrix-context/example --out runs/matrix-replay
```

打开新目录里的 `report.md` 查看评分和交易明细。`evaluation.json` 保留机器可读的小数、空白、错误类别与配对计数。命令会从账本、公式及原生观察重算它们。

## 换成自己的公式和账本

原生执行需要装有 Power BI Desktop 的 64 位 Windows 和 Windows PowerShell 5.1。在项目根目录按下列命令可以直接重跑随附样例。每个 `--out` 都使用新目录。

```console
python matrix.py run studies/matrix-context/example/lock.json --formula studies/matrix-context/reference-margin.dax --axis both --out runs/my-matrix
python matrix.py run studies/matrix-context/example/lock.json --model qwen --out runs/qwen-matrix
```

第一条命令的两个输入分别可以换成自己的锁定账本和 UTF-8 公式文件。在工作台的“自带账本”中选第 07 题，输入交易后锁定并下载；已有草稿也可运行 `python ledger.py lock 我的草稿.json --out 我的账本.json`。公式文件可写表达式或“度量名 = 表达式”。`--model` 可选 `qwen` 或 `phi`，使用项目已存的第 07 题真实初稿。一次运行检验一条公式。[填写与锁定方法](../../examples/ledgers/README.md)

| 选项 | 实际比较的日期字段 |
| --- | --- |
| `--axis fact` | 销售明细日期 `Sales[SaleDate]` |
| `--axis dimension` | 日期表日期 `D[Date]` |
| `--axis both`（默认） | 两个布局各执行一次矩阵及配对单格查询，并核对换字段前后的结果 |

## 怎样读九格示例

这份工程账本有 6 笔销售、3 家门店、5 个有交易的门店日，因此每种布局有 5 个明细、3 个小计和 1 个总计。公司收入 600，成本 378，毛利率为 37%。江湾店 10 月 30 日两笔销售的收入合计 200，成本合计 160，应显示 20%。南岸门店同一天收入等于成本，应显示 0%。北站店有 18 元成本、收入为 0，应显示空白。

Qwen 初稿按销售明细日期通过 2/9 格，按日期表日期通过 6/9 格。江湾店和南岸门店的 4 个明细格在切换日期字段后都算对了。江湾店小计、南岸门店小计、公司总计仍有差异。对同一日期字段，矩阵与单格查询的模型值逐格相同。这是可复查的工程样例。独立作者试点另有自己的登记、分母与报告。

## 结果如何核对

- **坐标域。** 命令对整份账本考察有交易的门店日、小计和总计。作者在原账本填写的月份也用于构建日期表；其手算预期属于原先的业务复核。这里以交易主键、Python 计算和原生参考 DAX 核对每一格。每份空账本有 0 个应评分坐标。
- **错误归属。** 程序分别记录公式定义失败、单格求值失败、整批查询失败、缺行、重复或域外行、证据与参考值分歧。已核实的错误结果和无法取得观察的格子在报告里有各自的计数。可评分格为零时应结合应有坐标与未评分原因阅读。
- **归档。** `lock.json` 包含提交历史，`candidate.json` 包含原始文本、提取的表达式和来源，`request.json` 含模型、布局和实际 DAX 查询，`native.json` 保存原生观察及引擎版本。`manifest.json` 记录日期轴与输入摘要；回放会重新构造查询并核对摘要。自带账本的历史、交易与源码都应按作者同意的范围保管。
- **复核范围。** 本阶段执行原生语义模型查询。工作台并排查看和 Power BI Desktop 矩阵视觉对象联验属于下一阶段。[开发方案](PLAN.md)

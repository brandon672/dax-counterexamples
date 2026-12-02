# 用自己的账本复核毛利率公式

研究版另有四本在首次执行前锁定的新账。可查看全部 32 种配置下的结果，并从原始观察重建。[四账本冻结研究](frozen/README.md)

同一家店的同一笔销售，日期可以取自销售表，也可以取自日期表。下载交互示例后直接用浏览器打开，点击江湾店 10 月 30 日。左右两侧使用同两笔销售，日期表可见天数分别为 61 和 1。这解释了为什么调用 `SELECTEDVALUE(D[Date])` 的初稿会在其中一侧留下空白。可以切换到单格查询，查看同一字段与交易在不同查询中的结果。[交互示例](example/report.html) · [九格文字报告](example/report.md)

## 在工作台复核

从项目根目录运行 `python studio.py`，打开终端给出的本机地址，进入“自带账本”。选择第 07 题，填写交易和手算预期并锁定。也可以通过导入按钮选择随包的 `studies/matrix-context/example/lock.json`。进入复核步骤，选择 Qwen、Phi 或粘贴自己的 DAX，运行矩阵对照。打开报告后可切换矩阵与单格、只看异常，并点开明细、小计或总计。报告保留两种日期布局和用于这一格的交易编号。

下载 HTML 即可断网查看。要从原生观察重新计算结果，请同时保存完整归档，解压后将含 `manifest.json` 的目录传给下方的 `replay` 命令。修改账本后，先锁定新版本，再运行公式。

## 先用归档试一次

在项目根目录运行，使用 Python 3.11 或更新版本。回放只需 Python 标准库。

```console
python matrix.py replay studies/matrix-context/example --out runs/matrix-replay
```

打开新目录里的 `report.html` 可交互查看，`report.md` 可直接在 GitHub 阅读。`evaluation.json` 保留机器可读的小数、空白、错误类别与配对计数。命令从账本、公式及原生观察重算这三份文件。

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
- **Desktop 对照。** 用同六笔交易在 Power BI Desktop 中建立两张矩阵，展开“门店 → 日期”。矩阵值区域同时放业务参考、Qwen 和交易笔数，北站店即使两种毛利率都为空也有一笔交易可见。从性能分析器分别复制两条查询，按门店、日期和两个小计标记匹配九个坐标。结果用于复核这组字段与设置。[Desktop 报表与实测记录](desktop/README.md) · [开发方案](PLAN.md)

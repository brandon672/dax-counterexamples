# 在 Power BI Desktop 查看同一个度量值的两种矩阵布局

双击 [Matrix.pbix](Matrix.pbix)。报表内嵌六笔合成交易和 61 天日期表。两张矩阵都以门店为第一层，左边按交易表的 `Sales[SaleDate]` 展开，右边按关联日期表的 `D[Date]` 展开。两张表都显示独立参考毛利率、冻结的 Qwen 初稿和交易笔数。参考毛利率用当前格的总收入减总成本，再除以总收入。

![两张原生矩阵。两边总计均为 37%，Qwen 总计均为空。南岸二店 10 月 30 日的 Qwen 输出左边为空，右边为 0%。](visuals.png)

南岸“二店”10 月 30 日有一笔收入 60、成本 60 的交易，参考毛利率为 0%。同一笔交易换到日期表的日期轴，Qwen 从空白变为 0%。北站店有一笔收入为零的交易，两项毛利率均显示空白。矩阵默认抑制所有度量值都为空的行，显示的 `Transactions = COUNTROWS(Sales)` 使这笔有交易的空白毛利率仍然可见。“显示无数据的项”采用关闭状态。截图保留两个原生视觉对象的数据区域，中间的画布留白已裁去。

## 本次观测

2026-12-02，使用 Windows 版 Power BI Desktop 2.157.1354.0 打开 [项目源文件](Matrix.pbip)，在首次打开时点击“立即刷新”计算两个表。在“优化 → 性能分析器”中开始记录并刷新视觉对象，从每个矩阵复制查询并导出 [Desktop 原始事件](performance.json)。两份查询均使用 `TOPN(502, …)`，事件各记录 9 行。两层汇总标志来自查询返回的 `IsGrandTotalRowTotal` 和 `IsDM1Total`。

| 日期轴 | 日期明细 | 门店小计 | 总计 | Qwen 与参考相符 |
| --- | ---: | ---: | ---: | ---: |
| 交易表日期 | 5 | 3 | 1 | 2/9 |
| 日期表日期 | 5 | 3 | 1 | 6/9 |

将已加载数据的报告另存为 PBIX，单独复制到空目录，并用第二个 Desktop 进程打开。两张矩阵直接呈现全部九行。随包 [观测文件](observations.json) 中的 `query_result` 来自对原生视觉查询的 ADOMD 重放，`display_rows` 来自重开 PBIX 后读取的矩阵可访问性单元格。JSON 中的 `null` 代表 DAX BLANK，显示字符串 `""` 代表视觉上的空单元格。原始 DAX 的坐标按门店、日期以及两层汇总标志匹配，视觉表格的门店行和“总计”行则通过行标签复核。

## 复核

在仓库根目录运行以下命令，可在装有 Python 3.9 或更高版本的系统上复核归档。

```sh
python studies/matrix-context/desktop/verify.py
```

脚本检验 PBIX 中的视觉类型和字段、性能分析器导出的查询、[交易表查询](fact.dax)和[日期表查询](dimension.dax)。它对每个坐标检查缺行、额外行、重复、汇总标志、交易笔数、参考毛利率、Qwen 数值及画布显示，并与[第一阶段的结果](../example/evaluation.json)逐项核对。

要重跑当前报表里的 DAX，请打开本目录的 `Matrix.pbix`，在仓库根目录的 Windows PowerShell 中运行以下命令。`$out` 必须是尚未创建的目录，脚本将本次两轴结果一起写入，已有目录会得到提示。若同时打开多个名为 Matrix 的报表，可给脚本传入 `-DesktopProcessId` 指定目标进程。

```powershell
$out = Join-Path ([IO.Path]::GetTempPath()) ("matrix-replay-" + [guid]::NewGuid())
powershell -NoProfile -ExecutionPolicy Bypass -File studies/matrix-context/desktop/replay.ps1 -OutputDirectory $out
python studies/matrix-context/desktop/verify.py --replay-dir $out
```

要修改报表，打开 [Matrix.pbip](Matrix.pbip)。其[视觉配置](Matrix.Report/definition/pages)和[模型定义](Matrix.SemanticModel/model.bim)使用可读的项目源格式。第一次打开项目源文件时，按 Desktop 的提示刷新计算表。单文件 PBIX 已内嵌数据。

这次观测覆盖六笔工程样例中的一个冻结候选、同一份 Desktop 报表及两种展开的日期布局。性能事件的耗时仅用于定位本次捕获，样例的 2/9 和 6/9 是同一候选在这两个具体矩阵中的匹配数。

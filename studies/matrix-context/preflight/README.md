# 题 07 矩阵上下文工程预演

同三笔交易、同两条归档初稿，先改变查询是否实际分组，再改变门店下面的日期来自哪张表。在 Power BI Desktop Tabular 17.0.83.18 上，事实销售日期换成日期表日期后，Qwen 的两条门店日明细从空白变为正确数值。对每个日期字段分别比较时，两条模型初稿在标量与矩阵的六组对应坐标上结果均一致。

| 固定日期字段 | Qwen 标量 / 矩阵 | Phi 标量 / 矩阵 |
| --- | --- | --- |
| `Sales[SaleDate]` | 2/6 · 2/6 | 6/6 · 6/6 |
| `D[Date]` | 4/6 · 4/6 | 6/6 · 6/6 |

每种配置使用两条查询。矩阵查询一次原生执行返回门店与日期的三级结果，六行由三条门店日明细、两个门店小计和一个公司总计组成。标量查询用相同表、相同列逐个施加筛选，逐格核对交易主键和毛利率；标量记录中的小计标记仅作配对标签。每组 DAX 查询都写在同目录的文件中。

门店、日期都在分组层级中时，诊断表达式返回 11，只有门店在层级中时返回 10，公司总计返回 0。标量值始终为 0。这个诊断表达式由项目编写，只用于核验原生层级。评分使用单独存储的两条归档模型公式。

东店两笔交易分别产生 10% 和 50% 的毛利率，东店小计为 40%。西店一笔交易收入为零、成本为 20，明细和小计均为空白。公司分母为 400、成本为 260，毛利率为 35%。同一账本只有两个交易日期，关系从日期表单向筛选销售表。选择事实销售日时，日期表仍可见两天；选择日期表具体日期时，日期表只可见一天。Qwen 初稿使用 `SELECTEDVALUE(D[Date])`。它在东店两天正好表现出这个差别。

本次固定只看有交易的成员。矩阵查询用交易数确定哪些行可见，其他表达式通过 `IGNORE` 排除在空行筛除条件之外。有交易但毛利率为空白的西店行仍保留。这份记录来自一个合成账本的引擎查询。Power BI 报表视觉、显示无数据项、渲染和交互尚待单独验证。

## 离线核对

以下 PowerShell 命令从本文件所在目录运行。预演使用 v1.5.0 的引擎与归档模型公式。随包目录向上三级就是项目根目录。离线核对只需 Python 3.11 或更新版本。

```powershell
$repo = (Resolve-Path -LiteralPath '../../..').Path
python verify.py --repo "$repo" native-fact.json
python verify.py --repo "$repo" native-dimension.json
```

核对程序从交易重新计算各坐标的加权毛利率，核对返回的交易主键、可见日期数、分组状态、模型标识与表达式、原始回答摘要。原生记录还保存本次账本和两份实际查询的 SHA-256，统一剥离 UTF-8 BOM 并将换行规范化为 LF。只要输入发生实质变化，复核即失败。

## 重新执行原生引擎

在装有 Power BI Desktop 的 64 位 Windows 上运行以下命令。输出文件须为新文件。探针使用源码中的合成建模和引擎连接函数，在当前目录临时启动本机私有 Tabular 进程。原生记录中的测量时间随重跑更新。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\probe.ps1 -Repository "$repo" -DateAxis fact -ResultPath .\new-fact.json
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\probe.ps1 -Repository "$repo" -DateAxis dimension -ResultPath .\new-dimension.json
python verify.py --repo "$repo" new-fact.json
python verify.py --repo "$repo" new-dimension.json
```

两个 `native-*.json` 是真实原生测量记录。两个 `matrix-*.dax` 和两个 `scalar-*.dax` 是送入引擎的查询。`fixture.json` 存储合成输入，运行器按轴设置诊断表达式，并从仓库的 `studies/external-pilot/cohort.json` 读取模型表达式。

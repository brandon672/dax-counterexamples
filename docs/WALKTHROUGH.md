# 为什么一月的实收额从 80 变成了 0？

第 04 题要求按**实际到账日**统计回款。一月有一笔 80 的订单，但这笔钱在二月底才到账，因此一月实收应为 0。为演示两个日期关系，Codex 编写了下面两份固定公式，并分别交给 Power BI Desktop 的原生 Tabular 引擎执行。它们独立于模型生成与修复实验。[第 04 题公开题面](../benchdata/prompts.json)

## 在一页账本上核对

基准账本 `04-base` 有三笔回款。选择 2025 年一月时，默认的下单日期关系会选中第 1 笔。若沿到账日期筛选，三笔均落在一月之外。[账本数据](../benchdata/ledgers.py)

| 回款编号 | 下单日 | 实际到账日 | 金额 | 一月下单金额 | 一月实收金额 |
| --- | --- | --- | ---: | ---: | ---: |
| 1 | 2025-01-18 | 2025-02-28 | 80 | 80 | 0 |
| 2 | 2025-02-09 | 2025-02-10 | 20 | 0 | 0 |
| 3 | 2025-02-27 | 2025-03-01 | 50 | 0 | 0 |
| **合计** | | | **150** | **80** | **0** |

原式直接汇总 `P[Amount]`。模型默认通过 `D[Date] → P[OrderDate]` 传递月份筛选，所以引擎在一月返回 80。修复式在 `CALCULATE` 中用 `USERELATIONSHIP` 指定模型已有的 `D[Date] → P[ReceiptDate]` 关系，让本次度量按到账日选行。两式都用 `COALESCE` 把空集的结果显示为 0。[原公式](../examples/receipt-by-order.dax) · [修复公式](../examples/receipt-by-deposit.dax) · [USERELATIONSHIP 文档](https://learn.microsoft.com/en-us/dax/userelationship-function-dax)

| 基准账本的日期筛选 | 按业务口径应得 | 原公式实得 | 修复式实得 |
| --- | ---: | ---: | ---: |
| 2025 年一月 | 0 | 80 | 0 |
| 2025 年二月 | 100 | 70 | 100 |
| 2025 年三月 | 50 | 0 | 50 |
| 2025 年一月至二月 | 100 | 150 | 100 |
| 2025 年四月 | 0 | 0 | 0 |

二月应计入 2 月 28 日到账的 80 和 2 月 10 日到账的 20，合计 100。四月两种日期都没有交易，两式都得到 0。仅检查四月，这个归期错误就会漏过。

## 运行同一组检查

在装有 Power BI Desktop 的 Windows 机器上，从仓库根目录打开 PowerShell，分别运行下面两条命令。每条命令都会打印独立的 HTML 报告路径，同一目录还有逐格结果 `evaluation.json` 与引擎原始记录 `engine.json`。

```powershell
py -3 bench.py check --task 04 --formula examples/receipt-by-order.dax
py -3 bench.py check --task 04 --formula examples/receipt-by-deposit.dax
```

本次使用原生引擎 17.0.83.18。两式分别覆盖 6 份账本，每份检查 5 种日期筛选，共 30 格。原式通过 8 格，另 22 格有数值差异，退出码为 1。修复式通过全部 30 格，含 10 个留出检查格，退出码为 0。

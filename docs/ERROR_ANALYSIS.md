# 24 条模型初稿的错误复核

两种模型各回答相同的 12 道题，全部自然停止。按开发集逐条公式计，16 条出现引擎错误，7 条能运行但至少有一个结果与业务参考值不同，1 条通过全部开发检查。9 条原文带 Markdown 代码围栏；提取程序去除单个围栏及可识别的度量值名称后，24 条都取得了非空表达式。提取失败为 0 条。[模型原文](../artifacts/generations.json) · [提取与判定程序](../experiment.py) · [原生运行记录](../artifacts/development.json)

| 模型 | 初稿数 | 引擎错误 | 可执行，有数值或空值差异 | 开发检查全部通过 |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5-Coder-7B | 12 | 6 | 6 | 0 |
| Phi-4-mini | 12 | 10 | 1 | 1 |

下面按原文中的 `id` 定位五条初稿。原生记录保留了错误状态和统一的编译或求值失败提示，没有保存具体失效位置。文中指出的语法、列名和筛选方向问题来自对Codex 对原文、公开题面和关系方向的逐项核对。数值、空值及报错状态来自 Power BI Desktop Tabular 17.0.83.18。[冻结题面](../benchdata/prompts.json) · [引擎记录](../artifacts/development.json)

### 1. 有效购买客户数 · Qwen

`initial-qwen-coder-7b-02` 用围栏包住一条公式。提取后的开头是 `DISTINCTCOUNT(Sales[CustomerID]) FILTER Sales[Status] = "Paid"`。两个部分之间没有函数调用将状态条件施加到计数上，`FILTER` 后也没有函数调用所需的括号。开发场景 `02-dev` 的一月应得 2，引擎记录为错误，未返回数值。去掉围栏之后，这段公式正文依然存在。[模型原文](../artifacts/generations.json) · [DAX FILTER 函数](https://learn.microsoft.com/en-us/dax/filter-function-dax)

### 2. 有效购买客户数 · Phi

`initial-phi4-mini-02` 直接给出了带名称的度量值。它先用 `FILTER` 返回 Sales 的若干行，再把整张结果表作为 `DISTINCTCOUNT` 的参数；这个函数要求传入一列。原文还使用了 `Dates[Date]`，而题面提供的日期列是 `D[Date]`。同一个 `02-dev` 一月场景也报错。这里能识别出两处独立的问题，引擎记录没有给出它先遇到了哪一处。[模型原文](../artifacts/generations.json) · [DAX DISTINCTCOUNT 函数](https://learn.microsoft.com/en-us/dax/distinctcount-function-dax)

### 3. 批次退款订单率 · Phi

`initial-phi4-mini-11` 的原文包含 `Orders[OrderID] IN GROUP BY (Orders[OrderID])`，把 SQL 风格的 `GROUP BY` 放在 DAX 的 `IN` 右侧。程序已去除开头的度量名，保留了这段表达式。引擎在 `11-base` 和 `11-dev` 都记录了错误。这一条无法用来判断模型算出的退款率高了还是低了，因为引擎没有算出比率。[模型原文](../artifacts/generations.json) · [引擎记录](../artifacts/development.json)

### 4. 批次退款订单率 · Qwen

`initial-qwen-coder-7b-11` 在同一题算出了数值。基准数据一月有 3 笔订单，只有订单 1 发生了符合条件的正额已完成退款。它退了两次，按题意分子仍计 1。引擎在一月返回 1，业务参考值为 1/3；二月返回 1，参考值为 0。检查公式可见，分子在退款表 `R` 上施加条件，却统计 `Orders[OrderID]`。题面的单向关系从订单表指向退款表，这些退款条件不会反向缩小被计数的订单集合。[模型原文](../artifacts/generations.json) · [业务数据与参考计算](../bench_data.py) · [引擎记录](../artifacts/development.json)

### 5. 门店与公司购买客户数 · Qwen

`initial-qwen-coder-7b-01` 使用 `DISTINCTCOUNT(Sales[CustomerID])`。基准数据里客户 X 在两家店购买，公式返回 A 店 2 人、B 店 1 人、公司合计 2 人，三个数都正确。没有交易的 C 店返回 `BLANK`，参考计算给出数值 0。合并基准、开发及删行探针，这条公式的 7 个差异都属于同一种空集显示差异。冻结的第 01 题要求计算人数，但没有像第 02 题那样明写空集显示 0。统计沿用冻结的参考值；若要专门衡量跨店去重，应把空集显示约定列进公开题面，再另做一轮。[冻结题面](../benchdata/prompts.json) · [引擎记录](../artifacts/development.json)

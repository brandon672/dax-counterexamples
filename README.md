# DAX 反例实验室

**v0.1.0 · 验证大模型生成的 Power BI 度量值。** 给定业务口径和一个 DAX 表达式，工具通过真实的 Tabular 引擎计算候选值，再从原始交易独立计算期望值。发生差异时，报告列出具体交易、报表筛选、期望与实际，并展示撤掉改变后的结果。

**[直接打开已运行的实验报告](示例报告.html)** · [两周实验题单](docs/两周预实验题单.md) · [实验方法与下一版](docs/研究与版本.md)

## 先看两个业务问题

| 题目 | 原来的账本 | 如何触发错误 |
|---|---|---|
| 跨门店客户去重 | 公司有 3 名客户，各店人数相加也恰好为 3 | 同一客户去另一家店购物，公司客户仍是 3；错误公式算成 4 |
| 按到账月统计回款 | 3 月到账 100，4 月到账 50 | 把一笔 80 的到账日期推到 4 月。全期仍是 150，3 月应是 20；按下单日归期的公式仍算 100 |

本版有 2 个任务、16 份合成账本、每份 3 个报表范围。每题包含 1 条正确公式、1 条等价写法、1 条人为编写的错误公式和 1 条 Codex 根据业务说明生成的候选。共核对 192 个单元格，其中 144 个来自人工对照，48 个来自模型样本。两条模型候选出自同一次生成，提示词、原始回答和来源标记保存在 [examples/codex-generation.json](examples/codex-generation.json)。

## 在任意平台回放

只查看报告时，双击 `示例报告.html` 即可。回放与自动测试需要 Python 3.10+，使用 Python 标准库。项目目录中运行：

```console
python daxlab.py demo
python -m unittest discover -s tests -v
```

回放读取 [真实引擎记录](recordings/verified.json)，核对输入摘要与结果完整性，再根据当前账本重新计算业务期望。终端会显示新报告的保存路径。

## 在 Windows 重新运行 DAX

本版的实时执行依赖 64 位 Windows PowerShell 5.1 和带 Tabular 引擎的 Power BI Desktop 安装。执行器启动一个仅监听本机的私有实例，每份账本对应一个临时测试数据库。所有数据来自本项目。使用结束后关闭本次实例并清理临时目录。

```powershell
python daxlab.py verify
python daxlab.py prompt --task customers
python daxlab.py check --task customers --formula examples/customer-measure.dax --source "我的候选公式"
```

如果使用自定义安装目录，执行器会尝试通过开始菜单快捷方式定位。也可以在当前 PowerShell 会话显式设置，例如下面这条命令，将值替换为自己电脑上的实际路径：

```powershell
$env:PBI_DESKTOP_BIN = 'C:\Program Files\Microsoft Power BI Desktop\bin'
```

`verify` 重跑 6 条人工对照和 2 条保存的模型输出。`check` 接受用户提供的一个本地 DAX 度量表达式及可选来源说明，文件只需写等号右侧的表达式。`prompt --task receipts --out prompt.txt` 可单独导出回款题面。实时命令需要当前用户能启动本地分析服务、在项目所在卷创建临时测试模型。

默认输出目录是 `runs/命令-时间戳/`。也可用 `--out 新目录` 指定，每次运行生成 `report.html`、`evaluation.json`、`engine-record.json`。退出码 0 表示检查按预期完成；候选形式的 `check` 发现差异返回 1；执行错误或对照失效返回 2。`verify` 和 `demo` 会检查两条人工错误是否确实暴露、四条正确/等价对照是否均通过。

## 怎样判断和定位错误

- **业务计算。** 客户数由筛选后的客户编号集合求得，回款按实际到账日筛选并相加。回款原生模型含日历表、到订单日期的活动关系以及到到账日期的非活动关系。
- **候选空间。** 客户题枚举“2 家门店 × 4 个客户”的单笔新增，另有原始账本。回款题枚举把一笔到账日移到 3 个候选日期，保留日期有效且确有变化的组合，并加入原始账本。两题分别检查全公司及两家分店、全期及两个月份。
- **证据。** 工具优先选出需要改变项较少的失败样例；对有交易变化和筛选的样例，再查还原交易、撤去筛选时的表现。这里的最小性只涉及已枚举的一笔交易和一个筛选。人工对照、来源明确的模型候选分别标注。
- **产品边界。** 两个内置任务都提供独立业务口径。全套检查通过表示在列出的交易与筛选下相符。新业务应先补充可信参考计算与独立手算样例，再加入引擎适配器。

## 项目结构

| 文件 | 用途 |
|---|---|
| `daxlab.py` | 命令行入口、采录、回放、反例选择及撤销验证 |
| `cases.py` | 两项业务定义、交易变化、DAX 对照和独立 Python 参考 |
| `engine.ps1`、`engine/model.ps1` | 启动隔离的 Power BI Desktop Tabular 引擎，建表、设关系并执行 DAX |
| `report.py` | 生成离线 HTML，可展开原始账本、公式和逐格结果 |
| `recordings/`、`examples/` | 真实引擎数值、采录时间、模型题面和模型输出 |
| `tests/` | 回放完整性、错误归因、BLANK 和等价公式的回归检查 |

[MIT 许可](LICENSE) 适用于仓库内的原创代码与合成样例。Power BI Desktop 由用户本机提供。[微软 DAX 查询说明](https://learn.microsoft.com/en-us/dax/dax-queries) · [USERELATIONSHIP 说明](https://learn.microsoft.com/en-us/dax/userelationship-function-dax)

# DAX Counterexample Lab · DAX 反例实验室

用逐笔交易核对大模型写的 Power BI 公式。点开一个报表格，就能看到它用了哪些交易、业务上应得多少，以及微软 Tabular 引擎实际算出了什么。[English edition](../../README.md)

## 三天都算对了，你会签这张月报吗？

槐街店在这本合成账上只有三个营业日。按日期表分组，Qwen 写的公式给出的每日毛利率分别是 **0%、60%、−25%**，三格全部正确。现在要签字确认全月毛利率，你还想看哪几个数？

<details>
<summary><strong>展开核对四笔交易和月报总计</strong></summary>

| 营业日 | 交易编号 | 收入 | 成本 | 业务毛利率 | Qwen 按日期表分组 |
| --- | --- | ---: | ---: | ---: | ---: |
| 3 月 8 日 | 1001、1002 | 4 + 12 | 4 + 12 | 0% | 0% |
| 3 月 12 日 | 1003 | 210 | 84 | 60% | 60% |
| 3 月 19 日 | 1004 | 16 | 20 | −25% | −25% |
| **公司总计** | **全部四笔** | **242** | **120** | **50.41%** | **空白（BLANK）** |

3 月 12 日贡献了 242 元收入中的 210 元。公司总毛利为 122 元，月毛利率为 **122 ÷ 242 = 50.41%**。这本账只有一家店。到了公司总计，日期表里有 31 个可见日期，公式里的 `SELECTEDVALUE(D[Date])` 取不到唯一日期，最终返回空白。

</details>

**[在线核对四笔交易](https://brandon672.github.io/dax-counterexamples/) · [复现四本冻结账](../../studies/matrix-context/frozen/README.md) · [读两页论文附录](../../paper/MATRIX-STUDY.pdf)**

这家店是执行前就选定的讲解案例。四份新账共有 28 个业务坐标。把矩阵的日期字段从销售明细换到日期表，Qwen 的同一条初稿从 **3/28** 格正确变为 **17/28**，四本账各有至少一个汇总仍然出错。Phi 的一条初稿在两种布局均为 **28/28**。每种布局下，按相同字段逐格查询都复现了矩阵的数值和空白。[逐配置结果与分母](../../studies/matrix-context/frozen/REPORT.md)

## 在本地复核

后续实验把问题扩展到六个业务指标。同样只验六格，全部查门店日与留三格查汇总都拦下了新账证错的 5 份作答。一个手工设置的跨日客户重复计数错误则只有查汇总才能发现。36 份模型作答中有 18 份未通过原生定义检查。[两页实验附录](../../paper/ROLLUP-TRANSFER.pdf) · [逐条结果与复现](../../studies/rollup-transfer/README.md)

从正式版下载源码，在仓库根目录运行以下命令。Python 3.11 或以上版本即可从归档的原生结果离线重算，输出写入新目录，汇总见其中的 `REPORT.md`。[v1.6.0 正式发布](https://github.com/brandon672/dax-counterexamples/releases/tag/v1.6.0) · [槐街交互案例的离线版](../../docs/huai-street/README.md)

```console
python studies/matrix-context/frozen/study.py replay --out runs/matrix-study-replay
```

要用自己的账本和公式，在装有 Power BI Desktop 的 Windows 上运行 `python lab.py studio`，打开终端给出的网址，选择“自带账本”。另有一份**江湾店等三家店、六笔交易**的 Desktop 报表，可直接在 Power BI 画布上查看两种布局。[打开 Desktop 对照](../../studies/matrix-context/desktop/README.md) · [其他实验和完整命令](../../docs/GUIDE.md)

逐账户期末余额提供了一个两种六格查法得出不同结论的例子。Qwen 的一份真实作答算对筛查账的六个账户日，却在月末无人上报时，把余额 94、61 和公司总计 155 都显示为空白。换到两户都在期末上报的账上，同一公式的九格全部正确。[外部业务口径复验与原始证据](../../studies/account-balance/README.md) · [两页附录](../../paper/ACCOUNT-BALANCE.pdf)

## 一次改变日报设计的追问

在第 01 题的模拟评审里，C 店当天一条交易都没传来。项目发起人追问，店里究竟没有成交，还是数据没传齐？据此设计的购买客户数日报先检查上报状态。已确认报齐且没有交易的门店显示 **0 人**，仍待确认的门店显示**待核实**。评审记录保留了提问原话、原题评分，以及用独立日报样例验证这个决定的结果。[设计决定与原话](../../docs/reviews/01-empty-store.md)

[12 道业务题的原始研究](../../paper/STUDY.md) · [版本记录](../../CHANGELOG.md) · [贡献指南](../../CONTRIBUTING.md) · [引用](../../CITATION.cff) · [MIT 许可](../../LICENSE)

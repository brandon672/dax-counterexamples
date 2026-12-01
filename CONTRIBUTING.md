# 贡献指南

如果你会看报表，可以从一道业务题和几笔虚构交易开始。发布到 GitHub 后，打开 Issues → New issue →「提交一份自己的合成账本」，写下筛选条件、期望结果和理由。表单会记录提交预期时是否已经看过系统结果。通过离线方式参与也可以先填写相同字段，交给项目维护者复核。[账本表单](.github/ISSUE_TEMPLATE/business-ledger.yml)

项目发起人提出了研究与发布目标，并在 v1.1 的空门店案例中给出了自己的报表判断。Codex 协助开发软件、采集实验、起草文稿并执行复核。早期文稿的“人工指定”“人工对照”描述的是项目预设的样例或对照条件。项目发起人的原话、对原话的解释和代码计算出的结果可以分别查阅。[空门店讨论](docs/reviews/01-empty-store.md)

参与复核时，最有价值的记录往往很短：附一笔交易、自己的预期、实际的运行结果，以及看到差异后愿意改哪条业务约定。有不同意见时可以一起保留。公开署名由参与者选择。

反馈问题时请给出任务编号、公式、账本/筛选编号、期望与实际值，以及引擎版本。候选检查会将这些信息写入本机输出目录。对外交付只使用有权限公开的数据。

扩展研究任务时，先写一份对业务人员也清楚的题面，明确粒度、筛选和空值。随后在 `benchdata` 加入表结构、关系、独立 Python 计算、参考 DAX、手算锚点和有区分力的样例。保留现有归档与版本号。新增任务集以新版本维护，并同步更新验证器的任务清单与研究协议。

运行测试及离线回放：

```console
python -m unittest discover -s tests -v
python bench.py reproduce --out runs/contribution
```

Windows 原生适配器有单独的集成测试。在已安装 Power BI Desktop 的 64 位 Windows PowerShell 环境中运行：

```powershell
$env:DAXLAB_TEST_NATIVE = '1'
python -m unittest discover -s tests -p test_native_engine.py -v
```

发布版的表格与示例页面由同一条回放命令生成。涉及评分逻辑的变更请说明哪些结论随之变化，提供新的原生记录或可执行的回归样例。

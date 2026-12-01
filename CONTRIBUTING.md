# 贡献指南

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

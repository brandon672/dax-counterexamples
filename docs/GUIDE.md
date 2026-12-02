# 实验与命令 · Experiments and commands

各命令从仓库根目录执行。用 Python 3.11+ 回放已有观察只需标准库。运行新的 DAX 查询需要 Windows x64、Windows PowerShell 5.1 和安装在本机的 Power BI Desktop。命令中的 `--out` 取新的输出目录。工作台只监听本机，终端会显示地址。

## 按问题找材料

| 想查什么 | 在哪里开始 |
| --- | --- |
| 每日明细都对，为什么汇总会错？ | [槐街店四笔交易](huai-street/README.md) · [四账本冻结方案与重算](../studies/matrix-context/frozen/README.md) · [两页论文附录](../paper/MATRIX-STUDY.pdf) |
| Desktop 画布实际显示哪些格子？ | [单独的六笔交易 Desktop 案例、视觉查询与截图](../studies/matrix-context/desktop/README.md) · [九格文字版](../studies/matrix-context/example/report.md) · [工作台与矩阵 CLI](../studies/matrix-context/README.md) |
| 如何带自己的账本来？ | [工作台 13 秒演示](media/studio-demo.gif) · [空白模板与锁定说明](../examples/ledgers/README.md) · [毛利率样例](../examples/ledgers/margin/report.html) · [跨月回款样例](../examples/ledgers/receipts/report.html) |
| 怎么给独立填写者发同一套题？ | [参与者手册](../studies/external-pilot/AUTHOR.md) · [组织者收件与批量回放](../studies/external-pilot/README.md) · [内部校准结果](../studies/external-pilot/calibration.html)。截至 v1.6.0，独立作者实收 0 人。 |
| 订单没有回款、或门店收入为零，该补零吗？ | [空值对照与实验方法](../studies/blank-policy/README.md) · [逐格案例](../studies/blank-policy/explore.html) · [实验附录](../studies/blank-policy/REPORT.pdf) · [可粘贴的示例公式](../examples/paid-customers.dax) |
| 给模型一次提醒，究竟能修好哪些错误？ | [逐条对照](../studies/feedback/compare.html) · [反馈实验与回放](../studies/feedback/README.md) · [实验附录](../studies/feedback/REPORT.pdf) |
| 如何区分上报未齐与确实零成交？ | [项目发起人的模拟评审原话](reviews/01-empty-store.md) · [切换计分口径](reviews/empty-store.html) · [重放日报样例](../examples/daily_close.py) |
| 怎样从一笔到账追溯报表日期？ | [跨月到账示例和修正式](WALKTHROUGH.md) |
| 如何审阅最初的 12 题基准和一次修复？ | [原始研究稿](../paper/STUDY.md) · [PDF](../paper/STUDY.pdf) · [离线结果页](index.html) · [实验协议](PROTOCOL.md) · [错误分析](ERROR_ANALYSIS.md) · [实际模型初稿](../artifacts/generations.json) |

下载源码后，表中的 HTML 文件可直接用浏览器打开。

## 常用命令

以下命令分别用于查看题面、从引擎记录重算基准或冻结研究，以及运行回归测试。

```console
python bench.py list
python bench.py prompt --task 04
python bench.py reproduce --out runs/rebuilt
python studies/matrix-context/frozen/study.py replay --out runs/matrix-study-replay
python -m unittest discover -s tests -v
```

`runs/rebuilt/` 中有逐格 JSON、HTML 结果页和由该次评分生成的基准研究稿；冻结研究的汇总位于 `runs/matrix-study-replay/REPORT.md`。早期双题、192 格的原型可用 `python daxlab.py demo` 回放。

在 Windows 上可以用自己的公式发起原生检查。

```powershell
python studio.py
python bench.py check --task 01 --formula examples/store-sum.dax
python bench.py verify
```

`check` 的退出码 0 表示候选通过，1 表示出现差异或公式执行错误，2 表示输入或环境问题。`verify` 重跑归档候选。自定义安装可将 `PBI_DESKTOP_BIN` 指向含 `msmdsrv.exe` 和 ADOMD 程序集的 bin 目录。

## 从模型权重重新生成

下面的命令会重新采样初稿与修复稿。项目使用 Windows x64 上的 Vulkan 版 llama.cpp，两模型依次载入。首次准备需约 15 GB 临时空间。若已准备好缓存，可直接运行最后一条命令。

```powershell
$env:DAXLAB_LLM_HOME = Join-Path (Split-Path -Parent $PWD.Path) 'dax-llm-cache'
python prepare_inference.py
python bench.py experiment --work-dir runs/fresh-artifacts --out runs/fresh-report
```

`--work-dir` 支持续跑，模型版本、推理参数和权重摘要见清单。归档回答可用于校验计算结果；重新生成文本时，显卡和驱动可能影响输出。[模型清单](../inference_manifest.json) · [本地模型推理复现](本地模型推理复现.md)

## 源码入口

| 查什么 | 入口 |
| --- | --- |
| 题面、参考 DAX、Python 业务计算 | [benchdata](../benchdata/) · [bench_data.py](../bench_data.py) |
| 创建临时 Tabular 模型并执行查询 | [engine.ps1](../engine.ps1) · [engine](../engine/) |
| 推理、反馈、留出评测 | [inference.py](../inference.py) · [experiment.py](../experiment.py) · [study.py](../study.py) · [归档输入与输出](../artifacts/) |
| 本地工作台、批量收件与跑分 | [studio.py](../studio.py) · [pilot.py](../pilot.py) |
| 回归测试和持续集成 | [测试](../tests/) · [GitHub Actions](../.github/workflows/) |

[首页](../README.md) · [English overview](../README.en.md) · [研究路线](../ROADMAP.md) · [版本差异](../CHANGELOG.md) · [许可](../LICENSE) · [贡献指南](../CONTRIBUTING.md)

# DAX Counterexample Lab · DAX 反例实验室

当大模型写出一条 Power BI 度量值，怎样知道它在别的账本上仍算得对？在本地选一道业务题、粘贴公式，工作台会把真实 Tabular 引擎的结果与独立业务计算逐格核对。点开失败项，可以看到导致差异的交易、筛选、应得值和实得值。

[English](README.en.md) · [13 秒操作演示](docs/media/studio-demo.gif) · [实验报告（下载后打开）](docs/index.html) · [研究稿 PDF](paper/STUDY.pdf) · [研究稿 Markdown](paper/STUDY.md)

## 同一笔销售，换个日期字段，公式还算得对吗？

**四本新账的结果。** 先冻结账本与判分方法，再把两条现成初稿放到相同交易上。换用日期表字段后，Qwen 原式的矩阵正确格从 3/28 增到 17/28，四本账的明细全部算对，每本仍至少错一个汇总；Phi 原式在两种布局均为 28/28。保持字段不变时，两种查询给出了相同的数值和空白。仓库附全部原生观察，可用 Python 离线重算。[论文附录 PDF](paper/MATRIX-STUDY.pdf) · [冻结方案与复算方法](studies/matrix-context/frozen/README.md)

江湾店一天有两笔交易，收入共 200，成本共 160，毛利率应为 20%。同一条 Qwen 公式在一个日期字段下给出空白，换到另一个字段才得到 20%。下载交互示例打开，点江湾店 10 月 30 日，就能核对交易、日期表可见天数和原始公式。也可以在本地工作台的“自带账本”里锁定第 07 题，用自己的公式复核。[交互示例（下载后打开）](studies/matrix-context/example/report.html) · [工作台与离线回放指南](studies/matrix-context/README.md) · [九格文字报告](studies/matrix-context/example/report.md)

![江湾店两笔销售的毛利率应为 20%。按销售日期分组时模型返回空白，按日期表分组时返回 20%。](docs/media/matrix-workbench.png)

## 在另一位作者的账本上，补零还算得对吗？

v1.5.0 可以批量复核第 05 题的订单回款与第 07 题的毛利率。同一位作者先写下交易、筛选和预期，锁定两份账本后再看结果。报告把保留模型原式、一律补零和按业务口径处理的结果逐格并排，点开一个筛选就能查到原本正确的结果有没有被改错。

先看项目自编的两份校准账本。7 个筛选中有 4 个可计分，每格核对该题两条模型初稿，共 8 次观察。保留原式通过 4/8，一律补零也是 4/8，但这个相同的总分包含 2 格改对、2 格改错。按业务口径处理通过 5/8，改对 1 格。外部作者实收 **0 人、0 份账本**。运行 `python pilot.py calibrate --out runs/pilot-calibration` 可以从归档观察重算报告。[打开离线校准报告](studies/external-pilot/calibration.html) · [组织者收件与回放指南](studies/external-pilot/README.md) · [参与者填写手册](studies/external-pilot/AUTHOR.md)

## 带自己的账本来复核

五月，东店收入为零、成本为 50 元；西店收入和成本各 50 元。你会让两个门店都显示 0% 吗？在工作台中填入交易、选月份和门店、先保存自己的判断，然后揭示原生引擎的结果。这份项目样例里，东店毛利率为空白，西店为 0%；归档的 Qwen 公式在西店也返回了空白。[离线查看毛利率逐格报告](examples/ledgers/margin/report.html) · [跨月回款报告](examples/ledgers/receipts/report.html)

运行 `python studio.py`，在终端显示的本地地址打开「自带账本」。填账本和保存预期只需 Python 3.11+ 与浏览器，运行新的原生复核需要安装了 Power BI Desktop 的 Windows。你也可以把锁定 JSON 带到另一台机器复核。每次修改预期都保留上一个锁定版本。[使用说明和空白模板](examples/ledgers/README.md) · [研究路线](ROADMAP.md)

![在本地工作台录入门店交易、保存手算预期并锁定账本](docs/media/studio-ledgers.png)

## 同样是空白，什么时候能改成 0？

五月的订单一分钱都没收回来，回款金额应显示 **0**。另一张表里，东店五月收入为零、成本为 5 元，这个月的毛利率应当**留空**。新工作台可以检查一条公式究竟遇到了哪种情况，再用 Power BI 的原生引擎验证建议。打开离线对照页可以查看这两道题的交易和计算结果。[逐格看交易与三种结果](studies/blank-policy/explore.html) · [两页研究附录](studies/blank-policy/REPORT.pdf)

在预先固定的 24 份新账本上，24 条真实模型初稿中，保留原式有 2 条整题通过，一律补零和依据业务约定处理都得到 3 条。前者改对 10 格、改错 11 格，后者改对 3 格、改错 0 格。对 12 条本来正确的参考公式一律补零，有 5 条失去全过。37 条相关修订单独报告。[实验方法与复算命令](studies/blank-policy/README.md)

体验工作台可运行 `python studio.py`，选第 02 题，粘贴示例公式后点「检查空值修正」。这个 Qwen 原式在完整套件中通过 25/46 格，修正后通过 46/46 格。可下载修正式，也可以查看触发建议的逐格证据。[题 02 示例公式](examples/paid-customers.dax)

## 实测：把错误指出来，模型就能改对吗？

对同样的 16 条执行失败初稿，通用通知得到 1 条在全部范围能执行的修订，规则定位得到 0 条；两种策略在新账本上整题通过的都是 0 条。定位规则覆盖了 5 条初稿。题 02 的两条初稿还各收到了项目发起人委托 Codex 起草的一句提醒。Qwen 的修订能运行，40 格里算对 21 格，其余 19 格全部在应显示 0 时返回了空白。Phi 的这次修订仍有执行错误。

打开对照页可以并排查看原式、实际反馈、模型修订和同一筛选格的结果。包括回退复用在内共记录 34 个策略结果，实际调用模型 23 次。事后只为这道明确要求空集显示 0 的题补上空值处理，同一个 Qwen 表达式通过了 40/40 格；这项改动在模型得分之外单列。[逐条对照页面](studies/feedback/compare.html) · [实验附录 PDF](studies/feedback/REPORT.pdf) · [事后核查与复现命令](studies/feedback/README.md)

## 一个值得争论的判分

C 店没有一行交易时，公式返回空白。业务题只说“统计不同购买客户数”，评分程序却要求显示 0。项目发起人追问，究竟是店里没人买，还是当天的数据没传齐？交互页可以切换空门店的计分口径，也可以模拟上报情况不明时店长会看到什么。独立的日报样例用原生 DAX 检查上报状态和交易行数。[交互演示](docs/reviews/empty-store.html) · [评审原话与数据](docs/reviews/01-empty-store.md) · [日报样例](examples/daily_close.py) · [下一项实验](docs/reviews/NEXT.md)

## 先跑一个例子

业务侧要按**到账日**统计回款，日期表默认却关联**下单日**。在第 04 题直接输入 `COALESCE(SUM(P[Amount]),0)`，原生引擎能执行，在示例账本的一月却返回 **80**，按到账日核算应为 **0**。报告可以回查这笔钱的两个日期。这个示例是刻意选取的错误公式。改用到账日期关系后，演示修正式通过全部 30 格。完整研究的模型候选均为实际生成，保留了每轮原回答。[逐笔账与可运行公式](docs/WALKTHROUGH.md)

| 想做什么 | 入口 | 需要的环境 |
| --- | --- | --- |
| 看两模型实测、公式与交易 | 解压后双击 `docs/index.html` | 浏览器，可离线 |
| 从原始记录重算结果与论文表格 | `python bench.py reproduce` | Python 3.11+ 标准库 |
| 粘贴自己的公式，获得原生反例报告 | `python studio.py`，打开终端显示的本地地址 | Windows x64、Power BI Desktop、Windows PowerShell 5.1、Python |
| 重跑归档候选的完整原生检查 | `python bench.py verify` | 同上 |
| 从零重新生成初稿与修复稿 | `python bench.py experiment`，完整命令见下 | 上述环境、支持 Vulkan 的 GPU、指定的本地模型 |

## 研究内容

项目有 12 份中文业务契约，覆盖客户去重、回款归期、毛利率和退款。48 份预设的合成账本中有 24 份用于留出评测，另从开发账本产生 33 份删行样本。每题的留出评测使用新账本和相同的筛选清单。Python 直接计算业务期望，并与独立编写的参考 DAX 校准。

我们保存了 Qwen2.5-Coder-7B-Instruct 与 Phi-4-mini-instruct 的 24 条原始回答。出现可观测数值错误的初稿分别收到三种反馈，只有格式或执行问题的初稿单独收到一次诊断。所有修订都有原始提示、模型输出与留出结果。研究稿列出主要结果、成对比较和题 01 空门店显示口径的敏感性分析。[完整实验协议](docs/PROTOCOL.md) · [模型原回答](artifacts/generations.json) · [真实错误案例](docs/ERROR_ANALYSIS.md)

本次实测中，24 条初稿有 1 条通过全部留出检查。7 条有数值差异的初稿分别接受三种反馈，另有 16 条收到执行失败通知。37 条修订均未通过全部留出检查。检查工具能定位具体错误，这两个模型在本次单轮设置下仍未完成修复。[逐条件结果与局部变化](paper/STUDY.md)

本项目用于核对有明确业务口径的任务。通过代表公式在所列交易与筛选中符合该口径。当前实验规模适合复核和扩展，对模型在其他企业或其他 DAX 任务上的表现应另行验证。

## 命令行

```console
python bench.py list
python bench.py prompt --task 04
python bench.py reproduce --out runs/rebuilt
python -m unittest discover -s tests -v
```

`runs/rebuilt/` 包含离线 HTML、逐格 JSON 和由同一次评估生成的研究稿。命令的 `--out` 接受新目录，以便保留每次运行。

Windows 上有 Power BI Desktop 时，还可执行：

```powershell
python bench.py check --task 01 --formula examples/store-sum.dax
python bench.py verify
python studio.py
```

`check` 的退出码 0 表示候选通过，1 表示发现差异或公式执行错误，2 表示输入或运行环境有问题。工作台只监听本机地址，当前会话的结果可在浏览器下载。自定义安装位置可通过 `PBI_DESKTOP_BIN` 指向含 `msmdsrv.exe` 和 ADOMD 程序集的 bin 目录。

## 从模型权重重跑整项研究

在已有缓存时直接执行最后一行。首次下载需约 15 GB 临时空间；两模型依次载入。本项目实际使用 Windows x64 与 Vulkan，采集和回放均可在本地完成。

```powershell
$env:DAXLAB_LLM_HOME = Join-Path (Split-Path -Parent $PWD.Path) 'dax-llm-cache'
python prepare_inference.py
python bench.py experiment --work-dir runs/fresh-artifacts --out runs/fresh-report
```

`--work-dir` 可续跑，`--out` 为一个新目录。模型版本、权重哈希、推理参数、断点续跑和诊断见[本地推理复现](docs/本地模型推理复现.md)。原生重跑用相同模型回答校验计算结果。重新生成模型文本时，GPU 和驱动差异可能带来输出变化。

## 仓库导览

| 路径 | 内容 |
| --- | --- |
| `benchdata/`、`bench_data.py` | 题面、账本与筛选、参考 DAX、Python 业务计算 |
| `engine.ps1`、`engine/` | 创建临时 Tabular 模型、安装度量、执行检查 |
| `inference.py`、`inference_manifest.json` | 固定权重的真实推理与请求溯源 |
| `experiment.py`、`study.py` | 生成反馈、评分、留出隔离、研究表格 |
| `artifacts/` | 归档模型输入/输出、原生开发与最终结果 |
| `studio.py`、`studio/` | 浏览器工作台 |
| `pilot.py`、`studies/external-pilot/` | 独立账本试点的收件、批量原生复核与离线回放 |
| `docs/index.html`、`paper/` | 自包含报告、可重建研究稿、打印版 PDF |
| `tests/`、`.github/workflows/` | 离线回归、可选原生集成测试、GitHub Actions 配置 |

早期双题原型、两条盲生成样本和 192 格结果可通过 `python daxlab.py demo` 重放。版本差异见[变更记录](CHANGELOG.md)。项目原创代码和合成账本采用 [MIT 许可](LICENSE)。模型权重、推理运行时和 Power BI 由各自发布方授权。新增业务案例请参考[贡献指南](CONTRIBUTING.md)。

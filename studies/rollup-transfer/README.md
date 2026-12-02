# 六格验收能发现哪些 DAX 汇总错误？

假设每条公式只能人工核对六个报表格。是把六格全部留给门店日，还是牺牲三个门店日，改查两项门店小计和公司总计？本实验让两种方法检查同一批公式，再用另外两本账核查被放行的公式。可直接查看逐条判定和第一个裁判反例。[实验报告](REPORT.md) · [机器可读结果](summary.json)

## 实验怎样配对

两个本地模型各回答六项业务指标，每个指标有三种中文提法，共 36 个作答位置。筛查账中两家门店各有三个营业日。策略 D 查全部六个门店日，策略 H 查执行前选定的三个门店日、两项小计和公司总计。每种策略的六格都通过才放行。预算衡量需要核账的格数，两种策略使用同一张原生矩阵。[18 个题面](prompts.json) · [筛查坐标与校准公式](protocol.json)

裁判账 A、B 各查九格，共 18 格。任一格与业务答案不符或出现可归因于候选的求值错误，即可证伪该公式。主要分母是这些已证错且原生引擎接受定义的作答，分子是其中被相应策略放行的份数。每次作答只计一次。提示变体共享业务定义，同一公式的格子共享交易；报告另列同题同模型内表达式按原文去重的结果。全部通过的公式仍可能在其他账本出错。[冻结方案](PROTOCOL.md) · [生成前的冻结提交 ad984b7](https://github.com/brandon672/dax-counterexamples/commit/ad984b722063ef6cb0e78c369e347203cac62f2e) · [三本账的交易](ledgers.csv)

## 用归档记录离线复现

在仓库根目录使用 Python 3.11 或以上版本执行。只需标准库，三份复现输出写入新目录。

```console
python studies/rollup-transfer/run_study.py replay --out runs/rollup-transfer-replay
```

程序核对模型原文及配置、冻结请求和原生结果摘要，再从交易独立重算业务期望值。两条手工校准公式检验正确结果及“明细全对、汇总有错”这两种情形。模型作答与校准分别归档。[模型原回答](evidence/generations.json) · [Power BI 原生记录](evidence/native.json) · [校准明细](controls.json)

下面的命令将报告、统计和校准明细逐字节与随仓库发布的版本比较。全部一致时打印 `OK`，有差异时打印文件名并返回非零退出码。

```console
python -c "from pathlib import Path; published=Path('studies/rollup-transfer'); rebuilt=Path('runs/rollup-transfer-replay'); changed=[n for n in ('REPORT.md','summary.json','controls.json') if (published/n).read_bytes() != (rebuilt/n).read_bytes()]; print(changed or 'OK'); raise SystemExit(bool(changed))"
```

## 在 Windows 重新采集

若要复核现有作答的引擎表现，在安装了冻结版本 Power BI Desktop 的 Windows 电脑上执行第一条命令。若还要从题面重新生成模型作答，先按本地推理说明准备权重及 Vulkan 运行时，再执行后两条。`--generations` 指向新采集目录里的 JSON 文件；每次选择新的结果目录。[本地模型准备](../../docs/本地模型推理复现.md) · [模型版本与校验值](../../inference_manifest.json)

```powershell
python studies/rollup-transfer/run_study.py record --cache runs/rollup-native-new-cache --out runs/rollup-native

python studies/rollup-transfer/generate.py generate --runtime-dir "../本地推理环境" --out runs/rollup-fresh/generations.json
python studies/rollup-transfer/run_study.py record --generations runs/rollup-fresh/generations.json --cache runs/rollup-fresh/cache --out runs/rollup-fresh/record
```

这次新采集也可以带到另一台电脑，用同一对模型回答与原生记录离线复现。

```console
python studies/rollup-transfer/run_study.py replay --generations runs/rollup-fresh/generations.json --native runs/rollup-fresh/record/native.json --out runs/rollup-fresh/replay
```

## 方法来源

DAXBench 提供了在 Power BI 上执行多条探针、按整项任务验收生成公式的先例。Zhong、Yu 与 Klein 在 Text-to-SQL 中用多个数据库上的执行结果近似判断语义正确性。本实验借鉴跨数据实例核验的思路，将筛查和裁判放在不同账本，直接比较两种同预算验收方式。[DAXBench 方法](https://www.daxbench.com/methodology) · [Zhong 等，EMNLP 2020](https://aclanthology.org/2020.emnlp-main.29/)

研究设计阶段使用了 Scientific Agent Skills 的实验设计工具辅助梳理对照、计数单位与解释边界。模型作答、引擎观察和业务计算来自本仓库所列文件。[Kassis 等，2026，Scientific Agent Skills](https://arxiv.org/abs/2609.00065)

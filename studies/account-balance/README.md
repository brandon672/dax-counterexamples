# 逐账户期末余额的六格验收

这个报表里的账户可能在不同日期最后一次上报。筛查账里，A01 于 3 月 25 日上报 94，B02 于 3 月 29 日上报 61，公司期末余额应为 155。只认全公司最后一天会算出 61。该例用于检查测量程序；模型是否另行犯了这种错，见逐份结果。[论文附录](../../paper/ACCOUNT-BALANCE.pdf) · [六份作答逐条判定](REPORT.md) · [校准公式的原生结果](controls.json)

业务定义取自 SQLBI 的逐客户末次上报口径。模型看到了表结构和业务要求。三本合成账、快照、答案及提示均由本项目准备。生成前固定了每本账的九个矩阵格、每格应取的快照编号和一个无本期快照的账户。正确数值由 SQLite、Python 和原生 DAX 三种实现交叉验证。[外部业务定义](https://www.daxpatterns.com/semi-additive-calculations/#first-and-last-date-by-customer) · [生成前的冻结提交](https://github.com/brandon672/dax-counterexamples/commit/0759b954239e8e812c56546690b3957eac97b436) · [完整方案](PROTOCOL.md)

## 读一份回答

在模型记录中按作答编号查找 `raw` 字段，即可看到真实回答。在原生归档中，`assignments` 把作答编号和账本映射到特定请求，`observations` 保留这些请求的实际引擎行。原生记录包含快照编号、余额、上下文和错误标记。六格筛查发生在第一本账；判错依据另两本账的 18 格，每本另测一个本期缺报账户。单项结果中的 BLANK、零和求值错误分别保留。[模型原文](evidence/generations.json) · [原生矩阵](evidence/native.json) · [逐格汇总](summary.json) · [项目自编快照](inputs.json) · [冻结答案](anchors.json)

## 离线复核

在仓库根目录使用 Python 3.11 或以上版本，以下命令只需标准库。第一条从原始快照重新找出每户末次快照；第二条将登记的模型和引擎证据从头评分，并输出到一个新目录。

```console
python studies/account-balance/independent.py
python studies/account-balance/run_balance.py replay --out runs/balance-replay
python -c "from pathlib import Path as P; names=('summary.json','controls.json','REPORT.md'); assert all(P('runs/balance-replay', n).read_bytes() == P('studies/account-balance', n).read_bytes() for n in names); print('OK')"
```

## 在原生环境重新采集

Windows 电脑安装协议指定的 Power BI Desktop 引擎后，可仅重新计算已归档的作答。首次实跑用一个新的缓存目录；重试时可用相同缓存续跑。

```powershell
python studies/account-balance/run_balance.py record --cache runs/balance-rerun-cache --out runs/balance-rerun
```

若要从头向两份固定权重出题，先准备本地推理环境。以下命令另外保存这次回答和引擎结果，再用这一对新记录离线复核。[本地推理环境](../../docs/本地模型推理复现.md) · [冻结题面](prompts.json)

```powershell
python studies/account-balance/generate_balance.py generate --runtime-dir "../本地推理环境" --out runs/balance-new/generations.json
python studies/account-balance/run_balance.py record --generations runs/balance-new/generations.json --cache runs/balance-new/cache --out runs/balance-new/record
python studies/account-balance/run_balance.py replay --generations runs/balance-new/generations.json --native runs/balance-new/record/native.json --out runs/balance-new/replay
```

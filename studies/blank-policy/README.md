# 空值修正实验

在题 05 中，五月订单尚未收款时，这批订单的实际回款合计为 0。在题 07 中，如果销售收入为零，毛利率无定义。两道题都可能在 DAX 里得到 BLANK，但报表的业务约定不同。[打开离线逐笔对照](explore.html) · [研究附录 PDF](REPORT.pdf) · [完整结果表](REPORT.md)

## 试一次真实修正

在仓库根目录使用 Windows x64、Power BI Desktop、Windows PowerShell 5.1 和 Python 3.11 以上版本运行下面的命令。要在浏览器中操作，可运行 `python studio.py`，选择第 02 题并点「检查空值修正」。

```powershell
python bench.py suggest --task 02 --formula examples/paid-customers.dax --out runs/paid-customers
```

示例取自 v1.2 中 Qwen 收到项目发起人委托 Codex 起草的提醒后实际生成的公式，归档编号为 `codex-initial-qwen-coder-7b-02`。它按已付款、非空客户和选定日期去重。25 个开发格中有 12 格应为零却返回空白。命令先读取业务口径并执行开发检查，再用完整原题、v1.2 迁移账本、本轮新账本进行原生复核。原式在这 46 格中通过 25 格；修正式通过 46 格。这一示例在下述主要实验的样本之外。[示例公式](../../examples/paid-customers.dax) · [模型原回答](../feedback/recordings/responses.json)

每次给 `--out` 指定一个新目录。打开 `report.md` 可以看到是否建议修正，也可用 `suggestion.json` 追踪判定依据。开发检查出现其他类型的错误或题面未明确要求空集补零时，结果为 `abstained`。候选在后续复核中仍有差异时，结果为 `withheld`。只有 `verified` 才会生成 `suggested.dax`。

## 重算研究结果

24 条归档初稿来自 Qwen2.5-Coder-7B-Instruct 和 Phi-4-mini-instruct。37 条修订中有共享原式或相同文本的情况。另有 12 条正确参考用于检查误改。三个样本组在同一份新账本集合上独立汇总，每条公式只评它自己的两份账本。归档实验在本轮没有新增模型调用。[冻结协议](PROTOCOL.md) · [冻结的候选、规则决定与摘要](recordings/plan.json) · [原生引擎输出](recordings/native.json)

```console
python blank_study.py replay --out runs/blank-report
```

只须 Python 标准库就能从冻结输入与原生观察重建报告、逐格对照页和 JSON。要使用本机引擎重新执行相同请求，可从一个新的记录目录运行以下命令。

```powershell
python blank_study.py freeze --work-dir runs/blank-native
python blank_study.py run --work-dir runs/blank-native
python blank_study.py replay --work-dir runs/blank-native --out runs/blank-rerun
```

冻结时登记的是每条原式、无条件改式和规则选择的对应关系，以及新账本、原始归档和原生请求的 SHA-256。回放会逐项比对录制清单，并将每个筛选的参考 DAX 与独立 Python 计算对照。新账本覆盖 84 格，其中 20 格应留空、26 格是数值零、38 格为非零数。各笔交易均为项目内新编的合成数据。[账本与筛选](../../blank_challenge.py) · [逐题手算锚点](../../tests/test_blank_challenge.py)

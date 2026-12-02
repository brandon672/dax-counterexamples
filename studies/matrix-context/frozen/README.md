# 同一条公式，换四本新账

本研究复用第 07 题两条既有模型初稿，验证日期字段、查询方式和汇总层级如何影响毛利率。研究方案与输入先提交到本地 Git（`b39d71d`），运行器、计分程序和故障处理随后提交（`476e418`），之后才启动第一次原生执行。保留这两个提交就可以检查采集前已有的材料。下载的源码 ZIP 也含相同的冻结文件、分析代码和实测记录。[冻结方案](PROTOCOL.md) · [逐条件统计](REPORT.md) · [论文附录](../../../paper/MATRIX-STUDY.md)

## 用 Python 从原始观察重做分析

![四本账依次为不等权重、零收入有成本、跨店、稀疏。Qwen 换日期字段后分别多通过 3、2、6、3 格，Phi 在两种布局均全对。](matrix-results.png)

图中只展示矩阵查询，每格标出通过数和预期数。图由公开的 `summary.json` 生成。若已安装 Matplotlib，可用 `python studies/matrix-context/frozen/plot.py` 重画。

在仓库根目录运行以下两条命令，需要 Python 3.11 或更新版本。第一条检查四份账本和协议能从固定种子重建。第二条取归档中的模型初稿，按冻结输入重建全部查询，校验它们和原生响应的摘要，再逐格重新计算。

```console
python studies/matrix-context/frozen/generate.py --check
python studies/matrix-context/frozen/study.py replay --out runs/matrix-frozen-replay
```

打开新目录的 `REPORT.md` 或 `summary.json` 查看三个研究问题的配对分母与结果。`evaluations/weights-qwen.json` 可用于核对论文案例，每格含交易编号、收入、成本、Python 业务参考、引擎参考、候选输出、可见日期数及汇总标记。其余七组也各有自己的文件。打包的 `evidence/` 只保存原生响应和清单。回放读取这些观察即可重新评分。[首轮原生记录清单](evidence/manifest.json)

## 换到装有 Power BI Desktop 的 Windows 电脑

要重新采集，在仓库根目录运行下列命令。使用新的输出目录可保留本轮原始记录。正式分析的引擎版本为 17.0.83.18；若本机版本不同，运行器保留返回值和版本不符的原因供检查。

```console
python studies/matrix-context/frozen/study.py run --out runs/matrix-frozen-live
python studies/matrix-context/frozen/study.py replay --evidence runs/matrix-frozen-live/evidence --out runs/matrix-frozen-live-replay
```

要在工作台里自己点开这些交易，可导入 `inputs/weights.json` 等锁定账本，再选 Qwen 或 Phi 运行矩阵复核。六笔交易的原生 Desktop 画布案例有单独的报表、查询和截图；本研究四本新账的证据来自冻结查询的 Tabular 执行。[工作台操作](../README.md) · [六笔交易的 Desktop 对照](../desktop/README.md)

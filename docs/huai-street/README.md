# 槐街店的四笔交易 · Huai Street ledger

**[在线核账 · Open the live case](https://brandon672.github.io/dax-counterexamples/)** · [离线 HTML · Downloadable HTML](index.html)

要断网查看，可在 GitHub 上打开上面的离线 HTML，点文件工具栏的下载图标 **Download raw file**，再用浏览器打开保存的文件。下载主分支源码后，也可直接双击 `docs/huai-street/index.html`。

On GitHub, select **Download raw file** on the HTML file page. Open the saved file in your browser to explore the case offline.

| 交易编号 | 营业日 | 收入 | 成本 | 毛利 |
| --- | --- | ---: | ---: | ---: |
| 1001 | 2024-03-08 | 4 | 4 | 0 |
| 1002 | 2024-03-08 | 12 | 12 | 0 |
| 1003 | 2024-03-12 | 210 | 84 | 126 |
| 1004 | 2024-03-19 | 16 | 20 | −4 |
| **合计** | | **242** | **120** | **122** |

## 同一条 Qwen 公式，换一个日期字段

| 矩阵里的格子 | 业务毛利率 | 按销售明细日期 `Sales[SaleDate]` | 按日期表日期 `D[Date]` |
| --- | ---: | ---: | ---: |
| 3 月 8 日 · 1001、1002 | 0% | BLANK | 0% |
| 3 月 12 日 · 1003 | 60% | BLANK | 60% |
| 3 月 19 日 · 1004 | −25% | BLANK | −25% |
| 槐街店小计 | 50.41% | BLANK | BLANK |
| 公司总计 | 50.41% | BLANK | BLANK |

3 月 8 日营业且收支相等，**0%** 有两笔交易支持。按销售明细日期分组时，公式取日期所用的 `D[Date]` 在这个明细格里仍有 31 个可见日期，最终返回空白。改用日期表分组后，它只看到当天，便算出了 0%。公司总计在两种布局里都看到 31 天，这次 Qwen 都返回空白；四笔交易核出的毛利率是 122 ÷ 242，约 **50.41%**。[原始交易](../../studies/matrix-context/frozen/inputs/weights.json) · [Qwen 的原生查询返回](../../studies/matrix-context/frozen/evidence/weights-qwen.json)

## 离线复算

在仓库根目录运行以下命令（Python 3.11+）。打开输出中的 `evaluations/weights-qwen.json` 可核对上述五个坐标的交易编号和查询值。

```console
python studies/matrix-context/frozen/study.py replay --out runs/huai-street-replay
```

[四本冻结账的复算说明](../../studies/matrix-context/frozen/README.md) · [v1.6.0 研究源码与附件](https://github.com/brandon672/dax-counterexamples/releases/tag/v1.6.0) · [两页论文附录](../../paper/MATRIX-STUDY.pdf) · [English overview](../../README.en.md)

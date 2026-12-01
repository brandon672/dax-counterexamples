# 失败初稿的一次反馈修复

本实验复用 v1 的 16 条真实失败初稿，重新执行通用通知和规则定位两种策略。第 02 题还有两句由项目发起人委托 Codex 起草的提示。每条初稿仍由原模型修订一次。

[研究附录](REPORT.md) · [逐条公式对照（下载后离线打开）](compare.html) · [协议](PROTOCOL.md) · [完整计划及请求](recordings/plan.json) · [原始模型响应](recordings/responses.json) · [原生观察](recordings/native.json)

## 先看一条公式

打开对照页面，选择题 02 的 Qwen 或 Phi。查看同一条初稿分别收到了什么、模型改了哪几行，然后切换到一个相同的账本和筛选。合法 BLANK 和引擎执行错误会分别显示。两条委托提示的文字可以逐字核对。[委托提示](reviewer_notes.json)

对题 02 而言，先按业务条件筛记录，再统计不同客户，是业务目标。DAX 的 DISTINCTCOUNT 接收一列；CALCULATE 可以在指定筛选上下文中计算表达式。公式能运行后，还要检查空集、重复购买及日期筛选是否遵守原题。[DISTINCTCOUNT 文档](https://learn.microsoft.com/en-us/dax/distinctcount-function-dax) · [CALCULATE 文档](https://learn.microsoft.com/en-us/dax/calculate-function-dax)

## 第 02 题的 19 个空白格

Qwen 收到委托提示后，40 个筛选中算对 21 个。其余 19 个格子都应依题意显示 0，引擎返回 BLANK。看到该结果后，Codex 在已生成的表达式最外层加上 `COALESCE((原式), 0)`，保留内部表达式、交易和筛选，再次执行同一批 40 格。

| 通过格数 | 原模型修订 | Codex 事后编辑 |
| --- | ---: | ---: |
| 开发 | 13/25 | 25/25 |
| 已公开的历史留出 | 4/10 | 10/10 |
| 本轮新增账本 | 4/5 | 5/5 |
| 合计 | 21/40 | 40/40 |

这次核查把该公式的全部已观测差异定位到了空集输出。**40/40 属于事后编辑**，主实验对模型的得分仍按原文计算。第 01 题的空门店显示口径有歧义，而第 02 题在采集之前就要求空集显示 0。可运行 `python studies/feedback/blank_probe.py` 回放，加 `--live` 重新调用 Power BI。[机制核查](blank_probe.py) · [原生记录](blank-probe-record.json)

## 重建与重跑

在仓库根目录使用 Python 3.11 或更新的标准库即可从归档重新生成附录、可打开的 HTML 和逐格 JSON。

```console
python feedback_study.py replay --out runs/feedback-rebuilt
```

归档记录 23 次实际生成。5 条初稿命中规则，11 条使用通用回答作为定位策略的回退，因此 34 个策略结果中有 11 项共享生成和执行结果。两句委托代拟提示各单独生成了一次。初稿覆盖 11 道题；预定义的 12 份新账本中，题 07 没有符合入组条件的初稿。

端到端复现需要 Windows、Power BI Desktop、Vulkan GPU 和仓库清单指定的本地权重。已有缓存时可在 PowerShell 执行：

```powershell
python feedback_study.py freeze --work-dir runs/feedback-new
python feedback_study.py run --work-dir runs/feedback-new --runtime-dir "../本地推理环境"
python feedback_study.py replay --work-dir runs/feedback-new --out runs/feedback-new-report
```

实际缓存可替换成自己的目录。`run` 以冻结计划检查配置，按已成功写入的回答续跑；`replay --out` 写入新目录。引擎复核使用原始输出、输入摘要和逐格覆盖清单。[模型配置](../../inference_manifest.json) · [模型准备说明](../../docs/本地模型推理复现.md)

"""Generate the paired-feedback study appendix from evaluated formula records."""

from itertools import groupby


METRICS = (
    ("execution_pass", "全范围可执行"),
    ("development_pass", "开发全过"),
    ("heldout_pass", "公开留出全过"),
    ("transfer_pass", "新增账本全过"),
)
ARMS = {"generic": "通用通知", "located": "规则定位", "codex": "Codex 代拟"}
SPLITS = {"transfer": 0, "heldout": 1, "dev": 2, "base": 3, "probe": 4}


def _pairs(rows):
    grouped = {}
    for row in rows:
        parent, arm = row["parent"], row["arm"]
        if arm not in ARMS:
            raise ValueError(f"Unknown feedback arm: {arm}")
        group = grouped.setdefault(parent, {})
        if arm in group:
            raise ValueError(f"Duplicate feedback record for {parent}/{arm}")
        group[arm] = row
    if not grouped:
        raise ValueError("No paired feedback records")
    for parent, group in grouped.items():
        if not {"generic", "located"} <= group.keys():
            raise ValueError(f"Incomplete generic/located pair: {parent}")
        if len({(r["task"], r["model"], r["localized"]) for r in group.values()}) != 1:
            raise ValueError(f"Task, model or localization differs within {parent}")
        if not group["located"]["localized"]:
            shared = ["feedback", "extracted", "checks", *(k for k, _ in METRICS)]
            if any(group["generic"][k] != group["located"][k] for k in shared):
                raise ValueError(f"Unlocalized fallback differs from its generic result: {parent}")
    return [grouped[k] for k in sorted(grouped)]


def _total(label, rows):
    counts = [str(sum(r[key] for r in rows)) if rows else "—" for key, _ in METRICS]
    lengths = [len(r["feedback"]) for r in rows]
    length_text = f"{sum(lengths) / len(lengths):.1f}（{min(lengths)}–{max(lengths)}）" if lengths else "—"
    return "| " + " | ".join([label, str(len(rows)), *counts, length_text]) + " |"


def _code(text):
    """Preserve the feedback body even when it contains Markdown or backticks."""
    runs = [sum(1 for _ in run) for ch, run in groupby(text) if ch == "`"]
    fence = "`" * max([3, *(n + 1 for n in runs)])
    return f"{fence}text\n{text}\n{fence}"


def _paired_example(group):
    """Select the same scope in each arm, preferring transfer and disagreement."""
    observations = {}
    for arm, row in group.items():
        observations[arm] = {(c["split"], c["case"], c["scope"]): c for c in row["checks"]}
    keys = set(observations["generic"])
    if any(set(by_key) != keys for by_key in observations.values()):
        raise ValueError(f"Different check inventories for {group['generic']['parent']}")
    if not keys:
        return None
    def order(key):
        same = len({(by_key[key]["state"], by_key[key]["actual"]) for by_key in observations.values()}) == 1
        return (same, SPLITS[key[0]], key[1], key[2])
    key = min(keys, key=order)
    cells = {arm: by_key[key] for arm, by_key in observations.items()}
    if len({c["expected"] for c in cells.values()}) != 1:
        raise ValueError(f"Reference values differ between feedback arms at {key}")
    return key, cells


def _value(value):
    return "BLANK" if value is None else str(value)


def build_report(rows):
    """Render counts per original formula and comparisons only on shared parents."""
    pairs = _pairs(rows)
    located = [p for p in pairs if p["located"]["localized"]]
    unresolved = [p for p in pairs if not p["located"]["localized"]]
    special = [p for p in pairs if "codex" in p]
    coverage = {arm: {key: sum(p[arm][key] for p in pairs) for key in ("execution_pass", "transfer_pass")}
                for arm in ("generic", "located")}
    lines = [
        "# 哪一种反馈能帮模型改对 DAX？", "",
        f"从 v1.0 的执行失败初稿中取出 {len(pairs)} 条，以同一模型在同一题上的同一初稿为配对单位。"
        f"规则指出了其中 {len(located)} 条的具体问题。通用通知和规则定位两组分别有 "
        f"{coverage['generic']['execution_pass']} 条、{coverage['located']['execution_pass']} 条在全部范围均可执行；"
        f"在新增交易账本上，所有筛选都算对的分别有 {coverage['generic']['transfer_pass']} 条和 "
        f"{coverage['located']['transfer_pass']} 条。", "",
        "## 修订结果", "",
        "“全范围可执行”要求能提取公式并在开发、公开留出和新增账本的所有测试范围得到数值或合法 BLANK；即使数值算错，仍可能可执行。"
        "其余三列要求对应分区的每一格都与参考值一致。每行按初稿计数。各条反馈的长度以正文字符计，不含共享的题面与初稿。", "",
        "| 入组范围与提示 | 初稿数 | 全范围可执行 | 开发全过 | 公开留出全过 | 新增账本全过 | 平均反馈字符（最小–最大） |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, group in (("全部", pairs), ("可定位", located), ("未定位", unresolved)):
        for arm in ("generic", "located"):
            lines.append(_total(f"{label} · {ARMS[arm]}", [p[arm] for p in group]))
    lines += [
        "", f"在 {len(unresolved)} 条未定位初稿上，规则策略回退到同一条已生成的通用通知修订，直接复用计算结果。"
        "这些行反映策略的覆盖范围，只对应一次实际生成。", "",
        "## 同一初稿的变化", "",
        "从通用通知换为规则定位后，每个指标把一个初稿计入一列。分别列出两组都通过和两组都失败，以便看清持平的原因。", "",
        "| 范围 | 指标 | 新增通过 | 失去通过 | 同为通过 | 同为失败 |", "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for label, subset in (("全部", pairs), ("可定位", located)):
        for key, title in METRICS:
            outcomes = [(p["generic"][key], p["located"][key]) for p in subset]
            counts = [str(outcomes.count(pair)) for pair in ((False, True), (True, False), (True, True), (False, False))]
            lines.append("| " + " | ".join([label, title, *counts]) + " |")
    lines += ["", "## 项目发起人委托 Codex 代拟的提示", ""]
    if special:
        lines += [
            f"这组只覆盖 {len(special)} 条指定初稿，每条由 Codex 代拟一条反馈。下表只展示同时接受三种提示的初稿。", "",
            "| 任务 | 模型 | 提示 | 全范围可执行 | 开发全过 | 公开留出全过 | 新增账本全过 | 反馈字符 |",
            "| --- | --- | --- | --- | --- | --- | --- | ---: |",
        ]
        for group in special:
            for arm in ARMS:
                r = group[arm]
                passes = ["通过" if r[key] else "未通过" for key, _ in METRICS]
                lines.append("| " + " | ".join([r["task"], r["model"], ARMS[arm], *passes, str(len(r["feedback"]))]) + " |")
        lines += ["", "以下逐条列出实际送入修复流程的反馈正文。随后展示同一账本与筛选下的原生观察，"
                  "优先展示三组结果有差异的格，再优先新增账本。", ""]
        for group in special:
            base = group["generic"]
            lines += [f"### 任务 {base['task']} · {base['model']}", ""]
            for arm in ARMS:
                lines += [ARMS[arm], "", _code(group[arm]["feedback"]), ""]
            example = _paired_example(group)
            if example:
                (split, case, scope), cells = example
                reference = _value(cells["generic"]["expected"])
                lines += [f"观测位置为 `{case}` 的 `{scope}`（{split}），参考值为 {reference}。", ""]
                for arm in ARMS:
                    c = cells[arm]
                    if not group[arm]["extracted"]:
                        observation = "未能提取公式"
                    elif c["state"] == "error":
                        observation = "执行失败"
                    else:
                        observation = f"返回 {_value(c['actual'])}，" + ("与参考一致" if c["state"] == "pass" else "与参考有差异")
                    lines.append(f"- {ARMS[arm]}：{observation}。")
                lines.append("")
    else:
        lines += ["本次没有采集此条件的修订。", ""]
    lines += ["## 解释范围", "",
              "规则开发参考了已观察到的初稿错误。覆盖率和配对结果都受选题影响。v1.0 的留出账本现已公开；"
              "新增合成账本检验相同业务契约和筛选规则下的另一组交易。它们仍来自本项目，外部业务环境中的效果需要独立验证。", "",
              "同一题的两个模型共享题面，同一模型在不同题上的表现也可能相关。"
              "这些计数用于描述本次运行。反馈正文的字符数与具体内容同时变化，无法单独归因为定位、作者身份或反馈长度。", ""]
    return "\n".join(lines)

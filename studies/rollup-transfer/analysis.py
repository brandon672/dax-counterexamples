"""Candidate-level, paired analysis for two six-cell screening strategies."""
from collections import Counter
from itertools import groupby


LEDGERS = ("screen", "audit_a", "audit_b")
LEDGER_NAMES = {"screen": "筛查账", "audit_a": "裁判账 A", "audit_b": "裁判账 B"}
STATES = {"pass", "wrong", "candidate_error", "definition_error"}
PAIR_KEYS = ("both", "detail_only", "hierarchy_only", "neither")
LEVELS = {"detail": "门店日", "subtotal": "门店小计", "total": "公司总计"}


def _ordered_cells(cells):
    """Require complete ledgers before calling an all-pass screen or adjudication."""
    details = [(c["store"], c["day"]) for c in cells if c["level"] == "detail"]
    totals = [(c["store"], c["day"]) for c in cells if c["level"] == "total"]
    subtotals = [(c["store"], c["day"]) for c in cells if c["level"] == "subtotal"]
    stores = Counter(store for store, day in details)
    if (len(cells) != 9 or len(set(details)) != 6 or sorted(stores.values()) != [3, 3]
            or any(not store or not day for store, day in details)
            or len(subtotals) != 2 or set(subtotals) != {(s, None) for s in stores}
            or totals != [(None, None)] or any(c["state"] not in STATES for c in cells)):
        raise ValueError("Expected distinct 6 detail, 2 subtotal and 1 total cells on each ledger")
    return sorted(cells, key=lambda c: (("detail", "subtotal", "total").index(c["level"]),
                                        c["store"] or "", c["day"] or ""))


def _witness(ledger, cell):
    return {"ledger": ledger, **{k: cell[k] for k in ("level", "store", "day", "state", "expected", "actual")}}


def _candidate(record, selected):
    row = {k: record[k] for k in ("id", "task", "model", "variant")}
    row.update(status=record["status"], detail_pass=None, hierarchy_pass=None,
               audit_fails=None, audit_wrong_cells=None, audit_error_cells=None,
               audit_first_failure=None, detail_pass_rollup_fails={})
    if row["status"] == "unextractable":
        return row
    if row["status"] != "extracted" or not record.get("expression"):
        raise ValueError("Unknown generation status or empty extracted expression")
    if set(record["ledgers"]) != set(LEDGERS):
        raise ValueError("Expected one screen and two separate adjudication ledgers")
    ledgers = {name: _ordered_cells(record["ledgers"][name]) for name in LEDGERS}
    screen = ledgers["screen"]
    details = [c for c in screen if c["level"] == "detail"]
    if not selected.issubset({(c["store"], c["day"]) for c in details}):
        raise ValueError("Frozen detail coordinate absent from screening ledger")
    if any(c["state"] == "definition_error" for cells in ledgers.values() for c in cells):
        row["status"] = "definition_error"
        return row

    row["status"] = "defined"
    row["detail_pass"] = all(c["state"] == "pass" for c in details)
    hierarchy = [c for c in screen if c["level"] != "detail" or (c["store"], c["day"]) in selected]
    row["hierarchy_pass"] = all(c["state"] == "pass" for c in hierarchy)
    audit_failures = [_witness(name, c) for name in LEDGERS[1:] for c in ledgers[name]
                      if c["state"] != "pass"]
    row["audit_fails"] = bool(audit_failures)
    row["audit_wrong_cells"] = sum(c["state"] == "wrong" for c in audit_failures)
    row["audit_error_cells"] = len(audit_failures) - row["audit_wrong_cells"]
    row["audit_first_failure"] = next(iter(audit_failures), None)
    for name, cells in ledgers.items():
        if all(c["state"] == "pass" for c in cells if c["level"] == "detail"):
            failure = next((c for c in cells if c["level"] != "detail" and c["state"] != "pass"), None)
            if failure is not None:
                row["detail_pass_rollup_fails"][name] = _witness(name, failure)
    return row


def _counts(rows):
    defined = [r for r in rows if r["status"] == "defined"]
    faulty = [r for r in defined if r["audit_fails"]]
    pairs = Counter((r["detail_pass"], r["hierarchy_pass"]) for r in faulty)
    detail_misses = sum(r["detail_pass"] for r in faulty)
    hierarchy_misses = sum(r["hierarchy_pass"] for r in faulty)
    return {
        "attempts": len(rows), "defined": len(defined),
        "unextractable": sum(r["status"] == "unextractable" for r in rows),
        "definition_error": sum(r["status"] == "definition_error" for r in rows),
        "audit_fails": len(faulty), "audit_passes": len(defined) - len(faulty),
        "detail_admitted": sum(r["detail_pass"] for r in defined),
        "hierarchy_admitted": sum(r["hierarchy_pass"] for r in defined),
        "detail_false_admitted": detail_misses, "hierarchy_false_admitted": hierarchy_misses,
        "false_admission_difference_pp": (
            100 * (detail_misses - hierarchy_misses) / len(faulty) if faulty else None),
        "screen_all_detail_pass_rollup_fails": sum("screen" in r["detail_pass_rollup_fails"] for r in defined),
        "paired_false_admissions": dict(zip(PAIR_KEYS, (pairs[True, True], pairs[True, False],
                                                      pairs[False, True], pairs[False, False]), strict=True)),
    }


def analyze(records, selected_detail):
    """Analyze each scheduled generation; exact-text sensitivity keeps the first variant by ID."""
    selected = {tuple(pair) for pair in selected_detail}
    if len(selected) != 3 or len(selected_detail) != 3:
        raise ValueError("Three distinct screen details must be frozen before analysis")
    ordered = sorted(records, key=lambda r: (r["task"], r["model"], str(r["variant"]), r["id"]))
    if len({r["id"] for r in ordered}) != len(ordered):
        raise ValueError("Duplicate candidate identifiers")
    rows = [_candidate(r, selected) for r in ordered]
    groups = {}
    for key in ("task", "model"):
        groups[key] = {value: _counts(list(group)) for value, group in
                       groupby(sorted(rows, key=lambda r: r[key]), key=lambda r: r[key])}
    # An unextractable response has no expression to match; retain its scheduled slot.
    representatives = {}
    for generation, row in zip(ordered, rows, strict=True):
        key = (row["task"], row["model"], generation.get("expression")) if (
            generation["status"] == "extracted") else (row["id"],)
        representatives.setdefault(key, row)
    return {"selected_detail": [list(pair) for pair in sorted(selected)], "overall": _counts(rows),
            "by_task": groups["task"], "by_model": groups["model"], "candidates": rows,
            "unique_expression": _counts(list(representatives.values())),
            "representative_ids": [r["id"] for r in representatives.values()]}


def _ratio(numerator, denominator):
    if not denominator:
        return "0/0（无可比较对象）"
    return f"{numerator}/{denominator}（{100 * numerator / denominator:.1f}%）"


def _pair_row(name, counts):
    pair = counts["paired_false_admissions"]
    columns = [name, counts["attempts"], counts["defined"], counts["audit_fails"],
               _ratio(counts["detail_false_admitted"], counts["audit_fails"]),
               _ratio(counts["hierarchy_false_admitted"], counts["audit_fails"]),
               *(pair[key] for key in PAIR_KEYS)]
    return "| " + " | ".join(map(str, columns)) + " |"


def _value(value):
    return "BLANK" if value is None else format(value, ".8g")


def _describe(witness):
    if witness is None:
        return "—"
    coordinate = " ".join(str(v) for v in (witness["store"], witness["day"]) if v)
    actual = "求值错误" if witness["state"] == "candidate_error" else _value(witness["actual"])
    return (f"{LEDGER_NAMES[witness['ledger']]} {LEVELS[witness['level']]} {coordinate} "
            f"（期望 {_value(witness['expected'])}，实得 {actual}）")


def markdown(summary):
    c = summary["overall"]
    d = _ratio(c["detail_false_admitted"], c["audit_fails"])
    h = _ratio(c["hierarchy_false_admitted"], c["audit_fails"])
    delta = c["false_admission_difference_pp"]
    difference = "两率差未定义。" if delta is None else f"D 减 H 的误放率差为 {delta:.1f} 个百分点。"
    lines = ["# 六个检查格能否放行在新账本上出错的 DAX 公式？", "",
             f"共取得 {c['attempts']} 份回答，其中 {c['defined']} 条公式可在原生引擎中评分。"
             f"裁判账确认 {c['audit_fails']} 条有错。在这批公式中，只查明细的漏检率为 {d}，"
             f"兼查汇总的漏检率为 {h}。{difference}", "",
             "## 等预算配对", "",
             "每条公式在同一份筛查账接受两种检查。明细策略 D 查看全部六个门店日。"
             "混合策略 H 查看三个预先指定的门店日、两项门店小计和公司总计。"
             "每种策略都需六格全部正确才放行。H 中的门店日为 "
             + "、".join(f"{s} {day}" for s, day in summary["selected_detail"]) + "。", "",
             "两个裁判账各提供九格。十八格中发生数值不符、BLANK 与数值不符或可定位的候选求值错误，"
             "即确认该公式在裁判账有错。主要分母只包含这批可定义且已确认有错的公式。"
             "一条公式即使错了多格，在每项分母也只计一次。", "",
             "| 对象 | 回答数 | 可定义 | 裁判有错 | D 误放 | H 误放 | 双方误放 | 仅 D 误放 | 仅 H 误放 | 双方拦下 |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
             _pair_row("全部", c)]
    lines.extend(_pair_row("题 " + str(k), n) for k, n in summary["by_task"].items())
    lines.extend(_pair_row(str(k), n) for k, n in summary["by_model"].items())
    lines += ["", f"以全部 {c['attempts']} 次生成为分母，D 放行 {_ratio(c['detail_admitted'], c['attempts'])}，"
              f"H 放行 {_ratio(c['hierarchy_admitted'], c['attempts'])}。{c['unextractable']} 份无法提取，"
              f"{c['definition_error']} 条原生定义失败，两种策略均未放行。"
              f"{c['audit_passes']} 条可定义公式通过全部裁判格。", "",
              "## 相同表达式的敏感性检查", "",
              "在同一任务和模型内，字面完全相同的表达式只保留提示版本与编号顺序中的第一条。"
              "无法提取的回答各保留一次。", "",
              "| 对象 | 回答数 | 可定义 | 裁判有错 | D 误放 | H 误放 | 双方误放 | 仅 D 误放 | 仅 H 误放 | 双方拦下 |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
              _pair_row("同题同模型去重", summary["unique_expression"]), "",
              "## 明细全对、汇总出错的公式", "",
              f"在筛查账上，六个门店日全对、至少一个汇总错误的为 {c['screen_all_detail_pass_rollup_fails']} 条。"
              "以下列出筛查或裁判中观测到这种情况的全部候选和账本。"
              "同一公式与账本有多处错误时，依固定层级和门店排序列出第一个。", ""]
    witnesses = [(r["id"], w) for r in summary["candidates"] for w in r["detail_pass_rollup_fails"].values()]
    if witnesses:
        lines.extend(["| 候选 | 首处汇总错误 |", "| --- | --- |"])
        lines.extend(f"| `{candidate}` | {_describe(w)} |" for candidate, w in witnesses)
    else:
        lines.append("符合条件的公式与账本组合为 0。")
    lines += ["", "## 每条回答的裁判结果", "",
              "按任务、模型、提示版本和编号排序。发生错误时列出首个裁判反例，裁判账 A 优先于 B，"
              "账内按明细、小计、总计排序。", "",
              "| 任务 | 候选 | D | H | 裁判错值格 / 求值失败格 | 首个裁判反例 |",
              "| --- | --- | --- | --- | --- | --- |"]
    for r in summary["candidates"]:
        if r["status"] == "defined":
            d_label, h_label = ("放行" if r[key] else "拦下" for key in ("detail_pass", "hierarchy_pass"))
            result = f"{r['audit_wrong_cells']} / {r['audit_error_cells']}"
        else:
            d_label = h_label = "未放行"
            result = "无法提取" if r["status"] == "unextractable" else "定义失败"
        lines.append(f"| {r['task']} | `{r['id']}` | {d_label} | {h_label} | {result} | "
                     f"{_describe(r['audit_first_failure'])} |")
    lines += ["", "两个裁判账是本项目预先构造的合成数据。通过全部十八格，只说明这两本账中的已检条件成立。"
              "相同任务、模型与提示变体之间共享业务定义，格子也共享交易。结果按公式配对描述，"
              "可用于核查本批生成的筛查取舍，不能据此推断用户总体或给模型排名。", ""]
    return "\n".join(lines)

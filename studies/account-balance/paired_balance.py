"""Paired, formula-level evaluation of two six-cell screens on account balances."""
from collections import Counter
from itertools import combinations


LEDGERS = ("screen", "audit_a", "audit_b")
LEDGER_LABELS = {"screen": "筛查账", "audit_a": "留出 A", "audit_b": "留出 B"}
STATES = {"pass", "wrong", "candidate_error", "definition_error"}
PAIR_KEYS = ("both", "detail_only", "hierarchy_only", "neither")
BINS = ("0", "1-3", "4-9")


def _coords(cells):
    details = [(c["account"], c["day"]) for c in cells if c["level"] == "detail"]
    stores = Counter(a for a, day in details)
    subtotals = {(c["account"], c["day"]) for c in cells if c["level"] == "subtotal"}
    total = [(c["account"], c["day"]) for c in cells if c["level"] == "total"]
    if (len(cells) != 9 or len(set(details)) != 6 or sorted(stores.values()) != [3, 3]
            or any(not a or not day for a, day in details) or subtotals != {(a, None) for a in stores}
            or total != [(None, None)] or any(c["state"] not in STATES for c in cells)):
        raise ValueError("Expected 6 distinct account-days, 2 subtotals and 1 total per ledger.")
    return sorted(cells, key=lambda c: (("detail", "subtotal", "total").index(c["level"]),
                                        c["account"] or "", c["day"] or ""))


def _candidate(record, selected):
    row = {k: record[k] for k in ("id", "model", "variant")}
    row.update(status="unextractable", detail_pass=None, hierarchy_pass=None, audit_fails=None,
               screen_cells=[], screen_errors=[], audit_counts={}, boundary={}, first_audit_failure=None)
    if not record["results"]:
        if record["expression"]:
            raise ValueError("Missing native records for extracted expression.")
        return row
    if not record["expression"] or set(record["results"]) != set(LEDGERS):
        raise ValueError("Extracted expressions require three ledger records.")
    ledgers = {name: _coords(record["results"][name]["cells"]) for name in LEDGERS}
    probes = {name: record["results"][name]["boundary"] for name in LEDGERS}
    if any(c["level"] != "boundary" or c["state"] not in STATES or c["expected"] is not None
           for c in probes.values()):
        raise ValueError("Invalid dormant-account probe.")
    screen = ledgers["screen"]
    details = [c for c in screen if c["level"] == "detail"]
    if not selected <= {(c["account"], c["day"]) for c in details}:
        raise ValueError("Frozen mixed-screen coordinate not present.")
    row.update(boundary=probes, screen_cells=screen)
    states = {c["state"] for cells in ledgers.values() for c in cells} | {c["state"] for c in probes.values()}
    if "definition_error" in states:
        if len(states) != 1:
            raise ValueError("Formula definition status differs between cells or ledgers.")
        row["status"] = "definition_error"
        return row
    row["status"] = "defined"
    row["screen_errors"] = [c for c in screen if c["state"] != "pass"]
    mixed = [c for c in screen if c["level"] != "detail" or (c["account"], c["day"]) in selected]
    row["detail_pass"] = all(c["state"] == "pass" for c in details)
    row["hierarchy_pass"] = all(c["state"] == "pass" for c in mixed)
    failures = []
    for name in LEDGERS[1:]:
        failed = [c for c in ledgers[name] if c["state"] != "pass"]
        row["audit_counts"][name] = {state: sum(c["state"] == state for c in failed)
                                     for state in ("wrong", "candidate_error")}
        failures.extend({"ledger":name, **c} for c in failed)
    row["audit_fails"] = bool(failures)
    row["first_audit_failure"] = next(iter(failures), None)
    return row


def _counts(rows):
    defined = [r for r in rows if r["status"] == "defined"]
    faulty = [r for r in defined if r["audit_fails"]]
    pairs = Counter((r["detail_pass"], r["hierarchy_pass"]) for r in faulty)
    bins = {key: [] for key in BINS}
    for r in faulty:
        n = len(r["screen_errors"])
        bins["0" if n == 0 else "1-3" if n <= 3 else "4-9"].append(r["id"])
    d = sum(r["detail_pass"] for r in faulty)
    h = sum(r["hierarchy_pass"] for r in faulty)
    return {"attempts": len(rows), "defined": len(defined), "audit_fails": len(faulty),
            "audit_passes": len(defined) - len(faulty),
            "unextractable": sum(r["status"] == "unextractable" for r in rows),
            "definition_error": sum(r["status"] == "definition_error" for r in rows),
            "detail_admitted": sum(r["detail_pass"] for r in defined),
            "hierarchy_admitted": sum(r["hierarchy_pass"] for r in defined),
            "detail_false_admitted": d, "hierarchy_false_admitted": h,
            "false_admission_difference_pp": 100*(d-h)/len(faulty) if faulty else None,
            "paired_false_admissions": dict(zip(PAIR_KEYS, [pairs[True,True], pairs[True,False],
                                                           pairs[False,True], pairs[False,False]], strict=True)),
            "sparsity_bins": bins}


def _enumerate(rows):
    # All rows were ordered by coordinate before evaluation. Share exactly one mask across all candidates.
    defined = [r for r in rows if r["status"] == "defined"]
    shapes = {tuple((c["level"], c["account"], c["day"]) for c in r["screen_cells"]) for r in defined}
    if len(shapes) > 1:
        raise ValueError("Candidates do not share identical screening coordinates.")
    failed = [{i for i,c in enumerate(r["screen_cells"]) if c["state"] != "pass"}
              for r in defined if r["audit_fails"]]
    dist = Counter(sum(bad.isdisjoint(mask) for bad in failed) for mask in combinations(range(9), 6))
    return {str(misses): dist[misses] for misses in sorted(dist)}


def summarize(records, selected):
    chosen = {tuple(p) for p in selected}
    if len(chosen) != 3 or len(selected) != 3:
        raise ValueError("Require three preselected account-days.")
    ordered = sorted(records, key=lambda r:(r["model"], r["variant"], r["id"]))
    if len({r["id"] for r in ordered}) != len(ordered):
        raise ValueError("Duplicate response IDs.")
    rows = [_candidate(r, chosen) for r in ordered]
    unique = {}
    for record, row in zip(ordered, rows, strict=True):
        key = (row["model"], record["expression"]) if record["expression"] else (row["id"],)
        unique.setdefault(key, row)
    representatives = list(unique.values())
    return {"selected_detail": [list(p) for p in sorted(chosen)], "overall": _counts(rows),
            "by_model": {m:_counts([r for r in rows if r["model"] == m]) for m in sorted({r["model"] for r in rows})},
            "unique_expression": _counts(representatives), "representative_ids": [r["id"] for r in representatives],
            "six_cell_distributions": {"attempts": _enumerate(rows), "unique_expression": _enumerate(representatives)},
            "candidates": rows}


def _value(x):
    return "BLANK" if x is None else f"{x:.9g}"


def _witness(c):
    if c is None:
        return "—"
    actual = "候选求值错误" if c["state"] == "candidate_error" else _value(c["actual"])
    where = " ".join(v for v in (c["account"], c["day"]) if v) or "公司总计"
    return f"{LEDGER_LABELS[c['ledger']]} {where}（应 {_value(c['expected'])}，得 {actual}）"


def _result_row(name, counts):
    pairs = counts["paired_false_admissions"]
    vals = [name, counts["attempts"], counts["defined"], counts["audit_fails"], counts["detail_false_admitted"],
            counts["hierarchy_false_admitted"], *(pairs[key] for key in PAIR_KEYS)]
    return "| " + " | ".join(map(str, vals)) + " |"


def markdown(summary):
    c = summary["overall"]
    n = c["audit_fails"]
    lines = ["# 逐账户期末余额的六格配对复验", "",
             f"{c['attempts']} 份新作答中，{c['defined']} 份可在原生引擎求值，{c['definition_error']} 份定义失败，"
             f"{c['unextractable']} 份未提取到表达式。两本留出账的 18 格证实其中 {n} 份有错。", "",
             "D 查六个账户日。H 查三个冻结账户日、两个账户小计与公司总计。"
             "只有本策略六格都正确才放行。以下四格配对仅统计留出账已证错的可定义作答。", "",
             "| 口径 | 作答 | 可定义 | 留出证错 | D 误放 | H 误放 | 双方误放 | 仅 D 误放 | 仅 H 误放 | 双方拦下 |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
             _result_row("全体", c), *(_result_row(k,v) for k,v in summary["by_model"].items()),
             _result_row("同模型相同表达式去重", summary["unique_expression"]), ""]
    if n:
        lines += [f"已证错作答中 D 误放 {c['detail_false_admitted']}/{n}，H 误放 {c['hierarchy_false_admitted']}/{n}。"
                  f"配对差（D 减 H）为 {c['false_admission_difference_pp']:.1f} 个百分点。"]
    else:
        lines += ["本次两份留出账没有证错任何可定义的作答，误放率与差值无可用分母。"]
    lines += [f"全部作答中 D 放行 {c['detail_admitted']}/{c['attempts']}，H 放行 {c['hierarchy_admitted']}/{c['attempts']}。",
              "", "## 错误落在哪些筛查格", "",
              "留出证错之后，回看每份作答在筛查账上九格中的错格数。零格代表筛查账没有暴露该错误；"
              "一至三格允许六格选法产生差异，四格及以上保证任何六格组合都会遇错。", "",
              "| 错格数 | 作答数 | 作答编号 |", "| --- | ---: | --- |"]
    for key, ids in c["sparsity_bins"].items():
        lines.append(f"| {key} | {len(ids)} | " + (", ".join(f"`{i}`" for i in ids) or "—") + " |")
    lines += ["", "| 任取六格时误放几份已证错作答 | 84 种选法中占几种 |",
              "| ---: | ---: |"]
    for number, frequency in summary["six_cell_distributions"]["attempts"].items():
        lines.append(f"| {number} | {frequency} |")
    lines += ["", "同一张矩阵上枚举 84 种选法，是对位置的检查。"
              "同一模型的措辞变体与这些选法共享数据，不构成额外独立样本。",
              "", "## 每份作答的留出反例与缺报探针", "",
              "每本账另问一个只有期前快照的账户。业务答案为 BLANK。探针独立于九格矩阵，"
              "不改变放行和留出证错判定。末列依次给出筛查账、留出 A、留出 B 的探针结果；偏离 BLANK 时列出实际值或求值错误。", "",
              "| 作答 | D / H | 筛查错格 | A 错值 / 求值错 | B 错值 / 求值错 | 首个留出反例 | 缺报探针（筛查 / A / B） |",
              "| --- | --- | ---: | --- | --- | --- | --- |"]
    for r in summary["candidates"]:
        if r["status"] != "defined":
            label = "定义失败" if r["status"] == "definition_error" else "未提取"
            lines.append(f"| `{r['id']}` | {label} | — | — | — | — | — |")
            continue
        verdict = " / ".join("放行" if r[k] else "拦下" for k in ("detail_pass", "hierarchy_pass"))
        audit = [f"{r['audit_counts'][name]['wrong']} / {r['audit_counts'][name]['candidate_error']}" for name in LEDGERS[1:]]
        probes = " / ".join("正确" if r["boundary"][k]["state"] == "pass" else
                            "求值错" if r["boundary"][k]["state"] == "candidate_error" else
                            _value(r["boundary"][k]["actual"]) for k in LEDGERS)
        lines.append(f"| `{r['id']}` | {verdict} | {len(r['screen_errors'])} | {audit[0]} | {audit[1]} | "
                     f"{_witness(r['first_audit_failure'])} | {probes} |")
    lines += ["", "每条作答的九个筛查坐标、期望值、候选值与错误位置均见 [summary.json](summary.json)。"
              "两份留出账通过仅代表该范围内尚未发现错误。", ""]
    return "\n".join(lines)

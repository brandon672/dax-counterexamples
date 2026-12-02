"""Audit one task-07 matrix run against the transactions and the paired scalar queries."""
from collections import defaultdict
from decimal import Decimal
from html import escape
import math
import re

from bench_data import reference
from daxlab import input_hash
from experiment import equal
from matrix_queries import coordinate_batches


COORDINATE = ("Store", "Day", "StoreRolled", "DayRolled")
VIEWS = ("scalar", "matrix")
STATES = {
    "passed": "通过", "mismatch": "数值不符", "candidate_error": "公式求值失败",
    "missing": "缺行", "duplicate": "坐标重复", "query_error": "整批查询失败",
    "definition_error": "公式定义失败", "reference_disagreement": "双参考分歧",
    "evidence_disagreement": "交易或上下文不符",
}
AXES = {"fact": "销售明细日期", "dimension": "日期表日期"}
LABELS = {"matrix": "矩阵", "scalar": "单格"}
SCORED = {"passed", "mismatch", "candidate_error"}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _numeric(value):
    if value is None:
        return True
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _expected(case):
    groups = defaultdict(list)
    for row in case["tables"]["Sales"]:
        store, day = row["Store"], row["SaleDate"]
        groups[store, day, False, False].append(row)
        groups[store, None, False, True].append(row)
        groups[None, None, True, True].append(row)
    result = {}
    for key, rows in groups.items():
        store, day, store_rolled, day_rolled = key
        filters = []
        if not store_rolled:
            filters.append({"table": "Sales", "column": "Store", "values": [store]})
        if not day_rolled:
            filters.append({"table": "D", "column": "Date", "values": [day]})
        result[key] = {
            "store": store, "day": day, "store_rolled": store_rolled, "day_rolled": day_rolled,
            "level": "total" if store_rolled else "subtotal" if day_rolled else "detail",
            "line_ids": sorted(r["LineID"] for r in rows), "revenue": sum(r["Revenue"] for r in rows),
            "cost": sum(r["Cost"] for r in rows), "expected": reference("07", case, {"filters": filters}),
        }
    return result


def _key(row):
    if not isinstance(row, dict) or not all(k in row for k in COORDINATE):
        raise ValueError("矩阵原生记录缺少坐标。")
    store, day, store_rolled, day_rolled = (row[k] for k in COORDINATE)
    if (store is not None and not isinstance(store, str) or day is not None and not isinstance(day, str)
            or type(store_rolled) is not bool or type(day_rolled) is not bool):
        raise ValueError("矩阵坐标的成员或小计标志类型无效。")
    return store, day, store_rolled, day_rolled


def _validate_row(row):
    if (any(type(row.get(k)) is not int for k in ("RowsPresent", "VisibleDimensionDates", "ScopeValue"))
            or not isinstance(row.get("LineIDs"), str) or type(row.get("CandidateError")) is not bool
            or any(k not in row or not _numeric(row[k]) for k in ("MarginValue", "CandidateValue"))
            or row["CandidateError"] and row["CandidateValue"] is not None):
        raise ValueError("矩阵原生记录的计数、数值、交易标识或公式错误标志无效。")


def _score_cell(cell, row, definition_error):
    ids = ",".join(str(i) for i in cell["line_ids"])
    evidence = {"LineIDs": ids, "RowsPresent": len(cell["line_ids"]),
                "VisibleDimensionDates": cell["expected_visible_dates"], "ScopeValue": cell["expected_scope"]}
    cell["native"] = {k: row[k] for k in (*evidence, "MarginValue", "CandidateValue", "CandidateError")}
    cell["evidence_mismatches"] = [k for k, v in evidence.items() if row[k] != v]
    if cell["evidence_mismatches"]:
        return "evidence_disagreement"
    if not equal(cell["expected"], row["MarginValue"]):
        return "reference_disagreement"
    if definition_error is not None:
        return "definition_error"
    if row["CandidateError"]:
        return "candidate_error"
    return "passed" if equal(cell["expected"], row["CandidateValue"]) else "mismatch"


def _view(raw, batches, expected, axis, view, days, definition_error):
    if not isinstance(raw, dict) or not all(isinstance(raw.get(k), list) for k in ("rows", "errors")):
        raise ValueError("矩阵原生结果须包含行与整批错误清单。")
    grouped = defaultdict(list)
    for row in raw["rows"]:
        key = _key(row)
        _validate_row(row)
        if definition_error is not None and (row["CandidateValue"] is not None or row["CandidateError"]):
            raise ValueError("公式定义失败的原生记录仍含实际候选输出。")
        grouped[key].append(row)
    failures = {}
    for issue in raw["errors"]:
        if (not isinstance(issue, dict) or type(issue.get("batch")) is not int
                or not 0 <= issue["batch"] < len(batches) or issue["batch"] in failures
                or not _text(issue.get("message"))):
            raise ValueError("查询批次错误清单的编号、消息或唯一性无效。")
        failures[issue["batch"]] = issue["message"]

    cells = []
    counts = dict.fromkeys(STATES, 0)
    for batch_id, keys in enumerate(batches):
        for key in keys:
            cell = dict(expected[key])
            cell["expected_visible_dates"] = 1 if axis == "dimension" and not cell["day_rolled"] else days
            cell["expected_scope"] = (10 * (not cell["store_rolled"]) + (not cell["day_rolled"])
                                      if view == "matrix" else 0)
            rows = grouped.pop(key, [])
            if batch_id in failures:
                if rows:
                    raise ValueError("同一批次同时报告执行失败和结果行。")
                state = "query_error"
                cell["batch"] = batch_id
            elif not rows:
                state = "missing"
            elif len(rows) > 1:
                state = "duplicate"
                cell["row_count"] = len(rows)
            else:
                state = _score_cell(cell, rows[0], definition_error)
            cell["state"] = state
            counts[state] += 1
            cells.append(cell)
    unexpected = [{**dict(zip(COORDINATE, key)), "row_count": len(rows)} for key, rows in grouped.items()]
    scored = sum(counts[s] for s in SCORED)
    summary = {**counts, "expected_cells": len(cells), "scored": scored,
               "unexpected": sum(r["row_count"] for r in unexpected)}
    details = [c["state"] for c in cells if c["level"] == "detail"]
    rollups = [c["state"] for c in cells if c["level"] != "detail"]
    summary["details_pass_rollup_fails"] = None
    if details and rollups and scored == len(cells) and not unexpected:
        summary["details_pass_rollup_fails"] = (all(s == "passed" for s in details)
                                                and any(s != "passed" for s in rollups))
    return {"summary": summary, "cells": cells, "unexpected_rows": unexpected, "query_errors": raw["errors"]}


def _compare(left, right):
    counts = dict.fromkeys(("comparable", "excluded", "left_correct_only", "right_correct_only",
                            "both_correct", "both_failed", "value_pairs", "different_values"), 0)
    # Both lists follow the same canonical coordinate order after indexing by semantic keys.
    for a, b in zip(left["cells"], right["cells"], strict=True):
        if a["state"] not in SCORED or b["state"] not in SCORED:
            counts["excluded"] += 1
            continue
        counts["comparable"] += 1
        good_a, good_b = a["state"] == "passed", b["state"] == "passed"
        if good_a and good_b:
            counts["both_correct"] += 1
        elif good_a or good_b:
            counts["left_correct_only" if good_a else "right_correct_only"] += 1
        else:
            counts["both_failed"] += 1
        if a["state"] != "candidate_error" and b["state"] != "candidate_error":
            counts["value_pairs"] += 1
            if not equal(a["native"]["CandidateValue"], b["native"]["CandidateValue"]):
                counts["different_values"] += 1
    return counts


def evaluate(request, recording):
    """Score a verified request without running Power BI or using an author's monthly expectations."""
    if not isinstance(recording, dict) or recording.get("input_sha256") != input_hash(request):
        raise ValueError("矩阵原生记录与本次账本、公式、查询或日期轴的摘要不同。")
    raw = recording.get("result")
    if (not isinstance(raw, dict) or not _text(recording.get("recorded_utc"))
            or not _text(raw.get("engine")) or not _text(raw.get("version"))
            or "definition_error" not in raw or raw["definition_error"] is not None and not _text(raw["definition_error"])
            or not isinstance(raw.get("axes"), dict) or raw["axes"].keys() != request["queries"].keys()):
        raise ValueError("原生记录缺少日期轴、引擎信息、记录时间或公式定义状态。")
    case = request["case"]
    sales, dates = case["tables"]["Sales"], case["tables"]["D"]
    batches = coordinate_batches(sales)
    keys = [k for batch in batches for k in batch]
    expected = _expected(case)
    if len(keys) != len(expected) or set(keys) != expected.keys():
        raise ValueError("矩阵查询坐标与独立交易核账范围不同。")
    detail = sum(c["level"] == "detail" for c in expected.values())
    stores = len({r["Store"] for r in sales})
    domain = {"transactions": len(sales), "stores": stores, "calendar_days": len(dates),
              "occupied_store_days": detail, "no_transaction_store_days": stores * len(dates) - detail,
              "expected_cells": len(keys)}
    axes = {}
    for axis, queries in request["queries"].items():
        views = raw["axes"][axis]
        if axis not in AXES or not isinstance(views, dict) or set(views) != set(VIEWS):
            raise ValueError("矩阵原生记录缺少配对视图或包含未知视图。")
        axes[axis] = {}
        for view in VIEWS:
            chunks = batches if view == "scalar" else [keys] if keys else []
            if len(queries[view]) != len(chunks):
                raise ValueError("查询批数与预期矩阵坐标不匹配。")
            axes[axis][view] = _view(views[view], chunks, expected, axis, view, len(dates), raw["definition_error"])
    comparisons = {"matrix_vs_scalar": {axis: _compare(views["scalar"], views["matrix"])
                                        for axis, views in axes.items()}, "fact_vs_dimension": {}}
    if "fact" in axes and "dimension" in axes:
        comparisons["fact_vs_dimension"] = {v: _compare(axes["fact"][v], axes["dimension"][v]) for v in VIEWS}
    return {"engine": raw["engine"], "version": raw["version"], "recorded_utc": recording["recorded_utc"],
            "input_sha256": recording["input_sha256"], "ledger_lock_sha256": request["ledger_lock_sha256"],
            "definition_error": raw["definition_error"], "domain": domain, "axes": axes, "comparisons": comparisons}


def _label(value):
    # Native diagnostics and store labels may contain Markdown syntax or table separators.
    text = escape(str(value), quote=False)
    return re.sub(r"([\\\x60|*_\[\]~])", r"\\\1", " ".join(text.splitlines()))


def _number(value):
    if value is None:
        return "空白（BLANK）"
    # Decimal avoids overflowing a finite measure when scaling it for display.
    if value == 0:
        return "0%"
    percent = Decimal(f"{value:.12g}").scaleb(2).normalize()
    return format(percent, "f" if -5 <= percent.adjusted() <= 9 else "e") + "%"


def render_markdown(evaluation):
    d = evaluation["domain"]
    lines = ["# 第 07 题毛利率矩阵复核", "",
             f"引擎 {_label(evaluation['engine'])} {_label(evaluation['version'])}。"
             f"账本含 {d['transactions']} 笔交易、{d['stores']} 家有交易的门店。每个布局预期 {d['expected_cells']} 个坐标。",
             f"日期表覆盖 {d['calendar_days']} 天。有交易的门店日 {d['occupied_store_days']} 个；"
             f"这些门店在日期范围内另有 {d['no_transaction_store_days']} 个无交易门店日，排除在评分域外。",
             "本报告按整本交易生成门店日、小计和总计。作者锁定的月度筛选与手算预期单独保存在 lock.json，本次评分以逐笔业务计算和原生参考公式为依据。"]
    if "source" in evaluation:
        label = "自带公式" if evaluation["source"] == "user" else _label(evaluation["source"])
        lines.extend(["", f"候选来源为 {label}。[公式原文](candidate.json) · [生成的查询](request.json) · [原生观察](native.json)"])
    if "expression_sha256" in evaluation:
        lines.append("候选表达式 SHA-256 为 " + _label(evaluation["expression_sha256"]) + "。")
    lines.extend(["", "## 评分", "", "交易、上下文和双参考均可核对的格子进入数值比较。"
                  "其中公式求值失败计为一次失败。无法定位到具体格子的定义或查询故障单列。",
                  "", "| 日期字段 | 查询 | 通过 / 可评分 | 数值不符 | 公式求值失败 | 未评分 | 域外返回行 |",
                  "| --- | --- | ---: | ---: | ---: | ---: | ---: |"])
    for axis, views in evaluation["axes"].items():
        for view, info in views.items():
            s = info["summary"]
            ratio = f"{s['passed']}/{s['scored']}" if s["scored"] else "无可评分格"
            lines.append(f"| {AXES[axis]} | {LABELS[view]} | {ratio} | {s['mismatch']} | {s['candidate_error']} | "
                         f"{s['expected_cells'] - s['scored']} | {s['unexpected']} |")
    if evaluation["definition_error"] is not None:
        lines.extend(["", "公式定义失败。" + _label(evaluation["definition_error"])])
    lines.extend(["", "## 同格比较", "", "| 左侧 → 右侧 | 两侧可比较 | 仅左侧正确 | 仅右侧正确 | 两侧正确 | 两侧失败 | 排除 |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
    pairings = [(AXES[a] + " · 单格 → 矩阵", c) for a, c in evaluation["comparisons"]["matrix_vs_scalar"].items()]
    pairings.extend((LABELS[v] + " · 明细日期 → 日期表日期", c)
                    for v, c in evaluation["comparisons"]["fact_vs_dimension"].items())
    for title, c in pairings:
        lines.append(f"| {title} | {c['comparable']} | {c['left_correct_only']} | {c['right_correct_only']} | "
                     f"{c['both_correct']} | {c['both_failed']} | {c['excluded']} |")
    lines.extend(["", "## 逐格核账", "", "毛利率以百分比显示，evaluation.json 保留原始小数。空白（BLANK）与 0% 分别计分，破折号表示缺少可用的数值观察。"])
    for axis, views in evaluation["axes"].items():
        for view, info in views.items():
            lines.extend(["", f"### {AXES[axis]} · {LABELS[view]}", ""])
            for e in info["query_errors"]:
                lines.append(f"批次 {e['batch'] + 1} 执行失败。{_label(e['message'])}")
            for extra in info["unexpected_rows"]:
                parts = [extra[k] for k in COORDINATE]
                lines.append(f"域外坐标 {_label(parts)}，返回 {extra['row_count']} 行。")
            if not info["cells"]:
                lines.append("该账本没有有交易的报表坐标。")
                continue
            lines.extend(["", "| 门店 | 日期或层级 | 交易编号 | 收入 | 成本 | Python 参考 | 原生参考 | 模型值 | 可见日期数 | 结果 |",
                          "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"])
            for cell in info["cells"]:
                native = cell.get("native")
                ids = ", ".join(map(str, cell["line_ids"]))
                candidate = "—"
                if native and not native["CandidateError"] and evaluation["definition_error"] is None:
                    candidate = _number(native["CandidateValue"])
                day = cell["day"] or ("公司总计" if cell["store_rolled"] else "门店小计")
                state = STATES[cell["state"]]
                if cell["state"] == "evidence_disagreement":
                    state += "（" + ", ".join(cell["evidence_mismatches"]) + "）"
                lines.append(f"| {_label(cell['store'] or '全公司')} | {_label(day)} | {ids} | {cell['revenue']} | "
                             f"{cell['cost']} | {_number(cell['expected'])} | {_number(native['MarginValue']) if native else '—'} | "
                             f"{candidate} | {native['VisibleDimensionDates'] if native else '—'} | {state} |")
    return "\n".join(lines) + "\n"

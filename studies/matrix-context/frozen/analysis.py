"""Frozen descriptive analysis of the task-07 paired matrix experiment."""
from collections import Counter

from experiment import equal
from matrix_score import AXES, LABELS, SCORED, STATES


LEVELS = ("detail", "subtotal", "total")
AXIS_ORDER = ("fact", "dimension")
VIEW_ORDER = ("scalar", "matrix")
MODEL_ORDER = ("qwen", "phi")
BASELINE_ALL_PASS = ("phi",)
PAIR_COUNTS = ("expected", "comparable", "excluded", "left_only", "right_only", "both_pass",
               "both_fail", "value_pairs", "different_values", "unavailable", "unmatched_coordinate",
               "different_transactions", "unscored")


def _inspect(record, ledger, model, axis, view):
    domain = ledger["domain"]
    expected = dict(detail=domain["occupied_store_days"], subtotal=domain["stores"],
                    total=int(domain["transactions"] > 0))
    levels = {level: dict(expected=n, scored=0, passed=0) for level, n in expected.items()}
    counts = Counter()
    cells = {}
    unexpected = 0
    if record is None:
        counts["unavailable"] = domain["expected_cells"]
    else:
        result = record["axes"][axis][view]
        for cell in result["cells"]:
            key = tuple(cell[k] for k in ("store", "day", "store_rolled", "day_rolled"))
            state = cell["state"]
            if key in cells or state not in STATES:
                raise ValueError("Invalid or duplicate scored coordinate")
            counts[state] += 1
            cells[key] = cell
            level = levels[cell["level"]]
            level["scored"] += state in SCORED
            level["passed"] += state == "passed"
        if Counter(c["level"] for c in cells.values()) != Counter(expected):
            raise ValueError("Scored coordinate levels differ from the frozen domain")
        unexpected = sum(row["row_count"] for row in result["unexpected_rows"])
    row = dict(ledger=ledger["id"], model=model, axis=axis, view=view, acquired=record is not None,
               expected=domain["expected_cells"], passed=counts["passed"],
               scored=sum(counts[k] for k in SCORED), states=dict(counts),
               levels=levels, unexpected=unexpected)
    return row, cells


def _pair(n, left, right):
    counts = dict.fromkeys(PAIR_COUNTS, 0)
    counts["expected"] = n
    if not left or not right:
        counts["unavailable"] = n
    else:
        common = left.keys() & right.keys()
        counts["unmatched_coordinate"] = n - len(common)
        for key in common:
            a, b = left[key], right[key]
            if sorted(a["line_ids"]) != sorted(b["line_ids"]):
                counts["different_transactions"] += 1
                continue
            if a["state"] not in SCORED or b["state"] not in SCORED:
                counts["unscored"] += 1
                continue
            counts["comparable"] += 1
            good_a, good_b = a["state"] == "passed", b["state"] == "passed"
            bucket = {(True, True): "both_pass", (False, False): "both_fail",
                      (True, False): "left_only", (False, True): "right_only"}[good_a, good_b]
            counts[bucket] += 1
            if a["state"] != "candidate_error" and b["state"] != "candidate_error":
                counts["value_pairs"] += 1
                if not equal(a["native"]["CandidateValue"], b["native"]["CandidateValue"]):
                    counts["different_values"] += 1
    counts["excluded"] = n - counts["comparable"]
    return counts


def _pool(components):
    counts = {k: sum(c[k] for c in components) for k in PAIR_COUNTS}
    for key, condition in (("comparable_models", lambda c: c["comparable"]),
                           ("changed_models", lambda c: c["left_only"] + c["right_only"])):
        counts[key] = sorted({c["model"] for c in components if condition(c)})
    return {**counts, "by_ledger_model": components}


def _rollups(rows):
    counts = dict(groups=len(rows), eligible=0, with_rollup_error=0, all_rollups_passed=0,
                  unresolved_rollups=0, partial_rollups=0, detail_failed=0,
                  detail_unverified=0, no_scored_rollup=0)
    for row in rows:
        detail = row["levels"]["detail"]
        if detail["scored"] > detail["passed"]:
            counts["detail_failed"] += 1
            continue
        if not detail["expected"] or detail["scored"] != detail["expected"]:
            counts["detail_unverified"] += 1
            continue
        rollups = [row["levels"][kind] for kind in ("subtotal", "total")]
        expected, scored, passed = (sum(r[k] for r in rollups) for k in ("expected", "scored", "passed"))
        if not scored:
            counts["no_scored_rollup"] += 1
            continue
        counts["eligible"] += 1
        counts["partial_rollups"] += scored < expected
        if passed < scored:
            counts["with_rollup_error"] += 1
        elif scored == expected:
            counts["all_rollups_passed"] += 1
        else:
            counts["unresolved_rollups"] += 1
    return counts


def _historical(rows, grouping):
    cohorts = []
    for model in BASELINE_ALL_PASS:
        counts = {"model": model}
        for view in VIEW_ORDER:
            cohort = [r for r in rows if r["model"] == model and r["view"] == view]
            counts[view + "_failed"] = any(r["scored"] > r["passed"] for r in cohort)
            counts[view + "_complete"] = all(r["scored"] == r["expected"] and r["unexpected"] == 0
                                              for r in cohort)
        pairs = [c for g in grouping.values() for c in g["by_ledger_model"] if c["model"] == model]
        counts["covered"] = any(c["comparable"] for c in pairs)
        counts["paired_regressions"] = sum(c["left_only"] for c in pairs)
        if counts["scalar_failed"]:
            status = "already_failed_scalar"
        elif counts["scalar_complete"] and counts["paired_regressions"]:
            status = "new_matrix_failure"
        elif counts["scalar_complete"] and counts["matrix_complete"] and all(not c["excluded"] for c in pairs):
            status = "no_new_failure"
        else:
            status = "undetermined"
        counts["status"] = status
        cohorts.append(counts)
    return {"formulas": cohorts, "baseline_all_pass": len(cohorts),
            "covered": sum(c["covered"] for c in cohorts),
            "new_matrix_failure": sum(c["status"] == "new_matrix_failure" for c in cohorts),
            "undetermined": sum(c["status"] == "undetermined" for c in cohorts)}


def summarize(protocol, records):
    """Consume verified evaluations. Failed acquisition is an explicit None in the grid."""
    ledgers = protocol["ledgers"]
    if ([x["id"] for x in ledgers] != ["weights", "zero-cost", "cross-store", "sparse"]
            or set(protocol["models"]) != set(MODEL_ORDER)
            or tuple(protocol["axes"]) != AXIS_ORDER or tuple(protocol["views"]) != VIEW_ORDER):
        raise ValueError("Unexpected study grid")
    if set(records) != {(l["id"], m) for l in ledgers for m in MODEL_ORDER}:
        raise ValueError("Expected one record or acquisition failure for every scheduled ledger/model")
    configurations = []
    axis_pairs = {view: [] for view in VIEW_ORDER}
    group_pairs = {axis: [] for axis in AXIS_ORDER}
    for ledger in ledgers:
        for model in MODEL_ORDER:
            record = records[ledger["id"], model]
            spec = protocol["models"][model]
            if record is not None and (record["ledger_lock_sha256"] != ledger["lock_sha256"]
                    or record["source"] != spec["source"] or record["expression_sha256"] != spec["expression_sha256"]
                    or record["version"] != protocol["engine_version"] or record["domain"] != ledger["domain"]):
                raise ValueError("Evaluation differs from the frozen inputs or engine")
            grid = {}
            for axis in AXIS_ORDER:
                for view in VIEW_ORDER:
                    row, grid[axis, view] = _inspect(record, ledger, model, axis, view)
                    configurations.append(row)
            n = ledger["domain"]["expected_cells"]
            label = {"ledger": ledger["id"], "model": model}
            for view in VIEW_ORDER:
                axis_pairs[view].append({**label, **_pair(n, grid["fact", view], grid["dimension", view])})
            for axis in AXIS_ORDER:
                group_pairs[axis].append({**label, **_pair(n, grid[axis, "scalar"], grid[axis, "matrix"])})
    grouping = {axis: _pool(pairs) for axis, pairs in group_pairs.items()}
    rollup = {axis: {view: _rollups([r for r in configurations if r["axis"] == axis and r["view"] == view])
                     for view in VIEW_ORDER} for axis in AXIS_ORDER}
    return {"format": "dax-matrix-frozen-analysis/1", "seed": protocol["seed"], "version": protocol["engine_version"],
            "ledgers": [{"id": l["id"], "title": l["title"], "domain": l["domain"]} for l in ledgers],
            "configurations": configurations, "axis_effect": {v: _pool(p) for v, p in axis_pairs.items()},
            "rollup_effect": rollup, "grouping_effect": grouping, "historical": _historical(configurations, grouping)}


def _pair_table(groups, labels):
    lines = ["| 比较条件 | 两侧都对 | 左对右错 | 左错右对 | 两侧都错 | 可配对 / 预期 | 排除 | 数值改变 / 可比值对 | 对错改变的公式 / 可配对的公式 |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for key, c in groups.items():
        changed = "、".join(c["changed_models"]) or "无"
        lines.append(f"| {labels[key]} | {c['both_pass']} | {c['left_only']} | {c['right_only']} | {c['both_fail']} | "
                     f"{c['comparable']}/{c['expected']} | {c['excluded']} | {c['different_values']}/{c['value_pairs']} | "
                     f"{len(c['changed_models'])}/{len(c['comparable_models'])}（{changed}） |")
    return lines


def render_markdown(summary):
    rows = summary["configurations"]
    lines = ["# 更换日期字段与查询方式后，两条毛利率公式的表现", "",
             f"第 07 题的四份新合成账本，固定种子 {summary['seed']}，Tabular {summary['version']}。"
             f"计划 {len(rows)} 种配置，取得原生记录 {sum(r['acquired'] for r in rows)} 种。"
             "每份账本的同一条归档初稿执行两种日期布局，每种布局分别计算实际分组矩阵和使用相同字段筛选的单格。", "",
             "## 输入及评分域", "", "| 账本 | 交易 | 门店 | 日期表天数 | 有交易门店日 | 域外无交易门店日 | 每配置预期格 |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for ledger in summary["ledgers"]:
        d = ledger["domain"]
        lines.append(f"| {ledger['id']} · {ledger['title']} | {d['transactions']} | {d['stores']} | {d['calendar_days']} | "
                     f"{d['occupied_store_days']} | {d['no_transaction_store_days']} | {d['expected_cells']} |")
    lines += ["", "## RQ1 · 同一查询方式，销售明细日期换成日期表日期", "",
              "左侧取销售明细日期，右侧取日期表日期。按门店、日期、两层汇总标志及交易编号集合配对。"
              "业务参考与原生参考须一致。可定位的候选求值错误计入错误，缺行、重复、查询故障和证据不一致等保留在排除数内。"
              "比较输出数值时用原评分容差，空白与零有别，产生求值错误的配对没有可比数值。", "",
              *_pair_table(summary["axis_effect"], LABELS), "", "## RQ2 · 全部明细正确时，汇总还会错吗？", "",
              "每个组合是一份账本和一条公式。全部预定明细都通过且至少一个汇总可评分即纳入分母。"
              "部分汇总未评分时，若已有失败就计入确认失败；其余未能确认的组合列为未定。", "",
              "| 布局 | 查询 | 候选组合 | 纳入分母 | 已证实汇总失败 | 全部汇总正确 | 纳入但未定 | 明细已失败 | 明细未确认 | 无可评分汇总 |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for axis, views in summary["rollup_effect"].items():
        for view, c in views.items():
            lines.append(f"| {AXES[axis]} | {LABELS[view]} | {c['groups']} | {c['eligible']} | {c['with_rollup_error']} | "
                         f"{c['all_rollups_passed']} | {c['unresolved_rollups']} | {c['detail_failed']} | "
                         f"{c['detail_unverified']} | {c['no_scored_rollup']} |")
    lines += ["", "## RQ3 · 同一日期字段，单格换成分组矩阵", "",
              "左侧为单格，右侧为矩阵。左对右错表示该坐标只在矩阵中失败。", "",
              *_pair_table(summary["grouping_effect"], AXES), ""]
    hist = summary["historical"]
    labels = {"new_matrix_failure": "矩阵新增整条失败", "no_new_failure": "未出现新增整条失败",
              "already_failed_scalar": "新账本单格已失败", "undetermined": "证据不足，尚未确定"}
    lines.append(f"原套件整条通过 {hist['baseline_all_pass']} 条，本次有可配对格 {hist['covered']} 条；"
                 f"确认矩阵新增整条失败 {hist['new_matrix_failure']} 条，未定 {hist['undetermined']} 条。"
                 "新增要求全部新账本单格都通过，且至少一格在同字段矩阵中失败。")
    for c in hist["formulas"]:
        lines.append(f"\n{c['model']} 归类为“{labels[c['status']]}”。")
    lines += ["", "## 各账本、公式与层级", "",
              "每列报告通过格 / 可评分格；末列汇总未评分原因和额外返回行。完整失配位置见各账本原生归档。", "",
              "| 账本 | 公式 | 日期字段 | 查询 | 明细 | 门店小计 | 公司总计 | 总通过 / 可评分 | 预期 | 未评分原因或额外行 |",
              "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    for r in rows:
        levels = [f"{r['levels'][k]['passed']}/{r['levels'][k]['scored']}" for k in LEVELS]
        causes = [f"{STATES.get(k, '未取得记录')} {n}" for k, n in r["states"].items() if k not in SCORED and n]
        if r["unexpected"]:
            causes.append(f"域外返回行 {r['unexpected']}")
        lines.append("| " + " | ".join([r["ledger"], r["model"], AXES[r["axis"]], LABELS[r["view"]], *levels,
                                        f"{r['passed']}/{r['scored']}", str(r["expected"]), "、".join(causes) or "无"]) + " |")
    lines += ["", "同一公式在多个坐标重复出现。上述分母分别用于解释格、公式和账本组合。"
              "两条既有初稿、四个定向构造的账本与一个引擎版本，只能说明这组输入上的表现。", ""]
    return "\n".join(lines)

"""Compare three empty-result policies on new ledgers using archived DAX candidates."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

from bench import save
from blank_challenge import challenge_cases
from blank_policy import DEVELOPMENT, apply_contract, development_evidence, make_patch
from daxlab import input_hash, read_json, run_engine
from experiment import ROOT, SPLITS, assess, replay, request_for, split_state


HOME_DIR = ROOT / "studies" / "blank-policy"
RECORDS = HOME_DIR / "recordings"
COHORTS = {"draft": "模型初稿", "repair": "归档修订", "control": "正确参考对照"}
STRATEGIES = {"original": "保留原式", "all_zero": "全部补零", "guarded": "按契约和开发证据"}


def _prepare_with_evidence():
    tasks, drafts, _, repairs, reports, _, archive = replay()
    by_task = {t["id"]: t for t in tasks}
    candidates = drafts + repairs
    golds = [{"id": "gold-" + t["id"], "model": "reference", "task": t["id"], "expression": t["gold"]}
             for t in tasks]
    archive_req = request_for(tasks, candidates, set(SPLITS))
    dev_by_id = {r["id"]: [c for c in r["checks"] if c["split"] in DEVELOPMENT]
                 for r in reports + assess(archive_req, archive, golds)}
    # Assign canonical native ids per (task, exact text), while preserving all sample denominators.
    formulas = {g["id"]: g for g in golds}
    by_text = {(g["task"], g["expression"]): g["id"] for g in golds}

    def register(tid, expr):
        key = (tid, expr)
        if key not in by_text:
            fid = "expr-" + input_hash(key)
            by_text[key] = fid
            formulas[fid] = {"task": tid, "id": fid, "expression": expr, "model": "bench"}
        return by_text[key]

    entries = []
    evidence = {}
    for group, members in (("draft", drafts), ("repair", repairs), ("control", golds)):
        for g in members:
            task = by_task[g["task"]]
            development = {k: task[k] for k in ("prompt", "id")}
            development["cases"] = [{"id": c["id"], "split": c["split"],
                                     "scopes": [{"id": s["id"]} for s in c["scopes"]]}
                                    for c in task["cases"] if c["split"] in DEVELOPMENT]
            evidence[g["id"]] = development_evidence(development, dev_by_id[g["id"]])
            decision = apply_contract(task["prompt"], evidence[g["id"]])
            raw = register(g["task"], g["expression"])
            wrapped = register(g["task"], make_patch(g["expression"])) if g["expression"] else raw
            entries.append({"sample": g["id"], "parent": g.get("parent", g["id"]), "task": g["task"],
                            "model": g["model"], "group": group, "decision": decision,
                            "original": raw, "all_zero": wrapped,
                            "guarded": wrapped if decision["status"] == "suggest" else raw})

    challenge = challenge_cases()
    if set(challenge) != set(by_task) or any(len(items) != 2 for items in challenge.values()):
        raise ValueError("Expected two challenge ledgers per business contract.")
    testing = [{**task, "cases": challenge[task["id"]]} for task in tasks]
    formulas = list(formulas.values())
    req = request_for(testing, formulas, {"challenge"}, include_gold=False)
    plan = {"study": "1.3.0", "source_input_sha256": archive["input_sha256"],
            "challenge_sha256": input_hash(challenge), "native_input_sha256": input_hash(req),
            "strategies": STRATEGIES, "entries": entries}
    return plan, req, formulas, evidence


def prepare():
    return _prepare_with_evidence()[:3]


def freeze(directory):
    plan, _, _ = prepare()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "plan.json"
    if path.exists():
        if read_json(path) != plan:
            raise ValueError("Stored plan differs from the current decisions or challenge inputs.")
    elif any(directory.iterdir()):
        raise ValueError("Choose an empty directory to freeze a new experiment.")
    else:
        save(path, plan)
    return plan


def _verify_plan(directory, plan):
    if read_json(directory / "plan.json") != plan:
        raise ValueError("The native request or decision plan no longer matches its archive.")


def checked_plan(directory):
    plan, req, formulas = prepare()
    _verify_plan(directory, plan)
    return plan, req, formulas


def collect(directory):
    freeze(directory)
    _, req, formulas = checked_plan(directory)
    path = directory / "native.json"
    if path.exists():
        assess(req, read_json(path), formulas)
    else:
        rec = run_engine(req)
        assess(req, rec, formulas)
        save(path, rec)


def compare_cells(before, after):
    prior = {(c["case"], c["scope"]): c for c in before}
    revised = {(c["case"], c["scope"]): c for c in after}
    if not prior or prior.keys() != revised.keys() or len(prior) != len(before) or len(revised) != len(after):
        raise ValueError("Non-paired or duplicate native checks.")
    gained, lost, blank_lost = 0, 0, 0
    for key, a in prior.items():
        b = revised[key]
        if a["expected"] != b["expected"]:
            raise ValueError("Changed reference value between strategies.")
        gained += a["state"] != "pass" and b["state"] == "pass"
        regressed = a["state"] == "pass" and b["state"] != "pass"
        lost += regressed
        blank_lost += regressed and a["expected"] is None and b["state"] == "mismatch" and b["actual"] == 0
    return {"n": len(prior), "pass": split_state(after) == "pass", "improved": gained,
            "regressed": lost, "blank_to_zero_regressions": blank_lost}


def component_ablation(rows, observations, evidence):
    """Apply alternative gates to the same two archived expressions per candidate."""
    records = []
    summary = {group: {} for group in COHORTS}
    for row in rows:
        observed_evidence = evidence[row["sample"]]
        contract = row["decision"]["policy"] == "explicit_zero"
        development = observed_evidence["reason_code"] == "eligible"
        selected = {"original": False, "all_zero": True, "contract_only": contract,
                    "evidence_only": development, "guarded": contract and development}
        if selected["guarded"] != (row["decision"]["status"] == "suggest"):
            raise ValueError("The two gates disagree with the frozen decision.")
        variants = {}
        original_pass = row["scores"]["original"]["pass"]
        for variant in ("original", "all_zero"):
            score = row["scores"][variant]
            variants[variant] = {
                "expression_id": row[variant], "paired_cells": score["n"],
                "correct_cells": sum(c["state"] == "pass" for c in observations[row[variant]]),
                "all_pass": score["pass"], "gained_all_pass": score["pass"] and not original_pass,
                "lost_all_pass": original_pass and not score["pass"],
                "fixed_cells": score["improved"], "broken_cells": score["regressed"],
            }
        for arm, select_wrap in selected.items():
            variant = variants["all_zero" if select_wrap else "original"]
            metrics = {"records": 1, "selected": select_wrap,
                       "wrapped": variant["expression_id"] != row["original"],
                       **{k: v for k, v in variant.items() if k != "expression_id"}}
            totals = summary[row["group"]].setdefault(arm, {})
            for metric, count in metrics.items():
                totals[metric] = totals.get(metric, 0) + count
        records.append({**{k: row[k] for k in ("sample", "group", "model", "parent", "task")},
                        "policy": row["decision"]["policy"], "development": observed_evidence,
                        "selected": selected, "variants": variants})
    return {"analysis": "post hoc component ablation", "summary": summary, "records": records}


def evaluate(directory=RECORDS):
    plan, req, formulas, evidence = _prepare_with_evidence()
    _verify_plan(directory, plan)
    rec = read_json(directory / "native.json")
    observations = {r["id"]: r["checks"] for r in assess(req, rec, formulas)}
    rows = []
    for entry in plan["entries"]:
        base = observations[entry["original"]]
        scores = {k: compare_cells(base, observations[entry[k]]) for k in STRATEGIES}
        rows.append({**entry, "scores": scores})
    return {"source": plan["source_input_sha256"], "native_request": rec["input_sha256"],
            "challenge": plan["challenge_sha256"], "engine": rec["result"]["version"],
            "recorded_utc": rec["recorded_utc"], "rows": rows, "observations": observations,
            "ablation": {**component_ablation(rows, observations, evidence),
                         "challenge_sha256": plan["challenge_sha256"], "source_input_sha256": plan["source_input_sha256"],
                         "native_input_sha256": rec["input_sha256"], "engine_version": rec["result"]["version"]}}


def report(data):
    rows = data["rows"]
    lines = ["# 空值该不该补成 0？", "",
             "在 12 个 Power BI 业务任务的 24 份新增合成账本上，比较保留原式、无条件补零、依据题面和开发检查再决定三种处理。"
             "主要样本是 24 条模型初稿。37 条归档修订和 12 条正确参考公式分开计数。", "",
             "| 样本 | 处理 | 公式数 | 新账本全过 | 新增全过 | 失去全过 | 改对格 | 改错格 |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for cohort, label in COHORTS.items():
        members = [r["scores"] for r in rows if r["group"] == cohort]
        for key, name in STRATEGIES.items():
            full = sum(r[key]["pass"] for r in members)
            wins = sum(r[key]["pass"] and not r["original"]["pass"] for r in members)
            losses = sum(r["original"]["pass"] and not r[key]["pass"] for r in members)
            gained = sum(r[key]["improved"] for r in members)
            lost = sum(r[key]["regressed"] for r in members)
            lines.append(f"| {label} | {name} | {len(members)} | {full} | {wins} | {losses} | {gained} | {lost} |")
    lines += ["", "“新增全过”和“失去全过”以同一原式为对照。最后两列是观察格数，一个公式可占多格，"
              "相同表达式可能来自不同的采集记录。原生执行按题目和完整表达式去重，报告保留采集时的分母。", "",
              "## 哪些模型公式触发了建议", ""]
    selected = [r for r in rows if r["decision"]["status"] == "suggest" and r["group"] != "control"]
    if selected:
        distinct = len({(r["task"], r["original"]) for r in selected})
        lines += [f"规则选中 {len(selected)} 条记录，按题号和表达式全文去重后有 {distinct} 条。开发集上观察到的问题在新账本上未必重现。", "",
                  "| 归档候选 | 开发空值差异格 | 新增改对格 | 新增改错格 | 新账本全过 |",
                  "| --- | ---: | ---: | ---: | --- |"]
        for r in selected:
            s = r["scores"]["guarded"]
            passed = "是" if s["pass"] else "否"
            lines.append(f"| `{r['sample']}` | {r['decision']['evidence_count']} | {s['improved']} | {s['regressed']} | {passed} |")
    else:
        lines.append("此次归档模型候选均未触发建议。")
    damaged = [r for r in rows if r["group"] == "control" and not r["scores"]["all_zero"]["pass"]]
    ids = "、".join(r["task"] for r in damaged) or "无"
    lost = sum(r["scores"]["all_zero"]["blank_to_zero_regressions"] for r in damaged)
    lines += ["", "## 同样是五月，何时填零，何时留空", "",
              "题 05 按订单月份归集后续回款。第一份账本里，五月订单尚未回款，六月唯一到账的 20 元来自四月订单。"
              "第二份账本里，五月的一张订单在六月收 10 元、七月收 50 元，两笔都属于五月订单。", "",
              "题 07 计算毛利率。第一份账本里，东店有 5 元成本、收入为零，比率没有定义。"
              "第二份账本里，东店收入与成本各 50 元，毛利率恰好等于零。下表直接读取这四个筛选格的原生结果。", "",
              "| 样本与账本 | 业务期望 | 原式 | 全部补零 | 按契约和开发证据 |",
              "| --- | ---: | ---: | ---: | ---: |"]
    by_sample = {r["sample"]: r for r in rows}
    def display(value):
        return "BLANK" if value is None else f"{value:g}"
    for sample, tid, scope, label in (("initial-qwen-coder-7b-05", "05", "may", "Qwen 初稿 · 五月订单"),
                                     ("gold-07", "07", "may-east", "正确参考 · 五月东店")):
        row = by_sample[sample]
        for kind, description in (("edge", "第一份"), ("mixed", "第二份")):
            key = f"{tid}-v13-{kind}"
            observed = [next(c for c in data["observations"][row[k]] if c["case"] == key and c["scope"] == scope)
                        for k in STRATEGIES]
            values = [display(observed[0]["expected"])] + [
                "执行错误" if c["state"] == "error" else display(c["actual"]) for c in observed]
            lines.append("| " + " | ".join([f"{label} · {description}", *values]) + " |")
    lines += ["", "## 正确公式也可能被改坏", "",
              f"用无条件补零处理 12 条正确参考公式后，有 {len(damaged)} 条失去全过（题号 {ids}）。"
              f"其中 {lost} 个原本正确的 BLANK 格被改成了 0。独立 Python 参考与原生参考 DAX 逐格校验通过。", "",
              "## 使用范围", "",
              "研究表按测试前在开发集上做出的选择计分，工作台还会再次验证改式，复核通过才提供独立的 DAX 文件。"
              "规则仅识别本题库约定的空值措辞，不能从交易数据推断是否漏报。"
              "最初的灵感来自题 02 的已知案例。新交易经过预先固定，仍来自本项目；这项检验没有外部业务人员的独立评审。", "",
              f"原生引擎版本 {data['engine']}。", "",
              "新账本 SHA-256", "", "```text", data["challenge"], "```", ""]
    return "\n".join(lines)


def emit(directory, data):
    from blank_view import render
    from paper_render import to_html
    if directory.exists():
        raise ValueError("Choose a fresh output directory.")
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory.parent) as tmp:
        stage = Path(tmp) / "run"
        stage.mkdir()
        md = report(data)
        (stage / "REPORT.md").write_text(md, encoding="utf-8", newline="\n")
        (stage / "report.html").write_text(to_html(md), encoding="utf-8", newline="\n")
        (stage / "explore.html").write_text(render(data), encoding="utf-8", newline="\n")
        save(stage / "evaluation.json", {key: value for key, value in data.items() if key != "ablation"})
        save(stage / "ablation.json", data["ablation"])
        stage.rename(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="cmd", required=True)
    for name in ("freeze", "run", "replay"):
        cmd = subs.add_parser(name)
        cmd.add_argument("--work-dir", type=Path, default=RECORDS if name == "replay" else None,
                         required=name != "replay")
        if name == "replay":
            cmd.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.cmd == "freeze":
        p = freeze(args.work_dir)
        print("Frozen sample records:", len(p["entries"]), "challenge:", p["challenge_sha256"])
    elif args.cmd == "run":
        collect(args.work_dir)
        print("Verified native record:", args.work_dir / "native.json")
    else:
        data = evaluate(args.work_dir)
        emit(args.out, data)
        print("Rebuilt report:", args.out / "report.html")
        print("Ledger explorer:", args.out / "explore.html")


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print("Blank policy study:", exc, file=sys.stderr)
        sys.exit(2)

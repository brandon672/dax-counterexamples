"""Rescore the frozen study with an alternate display rule for task 01 only."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from experiment import ARTIFACTS, replay, split_state
from study import VERSION as STUDY_VERSION


PARTITIONS = ("development", "heldout", "all")
ARM_NAMES = {"initial": "初稿", "ordinary": "数值反馈", "random": "随机反例",
             "compact": "短反例", "compiler": "执行失败通知"}
STATE_NAMES = {"pass": "通过", "mismatch": "数值差异", "error": "执行或格式错误",
               "unobserved": "未观察"}


def context_inventory(task):
    """Count transactions from each ledger independently of expected and observed counts."""
    if task["id"] != "01":
        raise ValueError("The alternate rule is specified only for task 01")
    inventory = {}
    for case in task["cases"]:
        rows = case["tables"]["Sales"]
        for scope in case["scopes"]:
            filters = scope["filters"]
            if any((f["table"], f["column"]) != ("Sales", "Store") for f in filters):
                raise ValueError("Unsupported filter in the task 01 public contract")
            count = sum(all(row["Store"] in f["values"] for f in filters) for row in rows)
            inventory[case["id"], scope["id"]] = {"transactions": count, "filters": filters}
    return inventory


def alternate_state(task_id, cell, transaction_count):
    """An error has no observed scalar, even when its serialized actual value is null."""
    qualifies = (task_id == "01" and cell["state"] == "mismatch" and cell["expected"] == 0
                 and cell["actual"] is None and transaction_count == 0)
    return "pass" if qualifies else cell["state"]


def partition_states(checks):
    return {"development": split_state([c for c in checks if c["split"] != "heldout"]),
            "heldout": split_state([c for c in checks if c["split"] == "heldout"]),
            "all": split_state(checks)}


def count_formulas(items):
    return {"n": len(items), **{
        partition: {policy: sum(row[policy][partition] == "pass" for row in items)
                    for policy in ("strict", "alternate")}
        for partition in PARTITIONS}}


def audit(artifacts=ARTIFACTS):
    tasks, drafts, _, repairs, results, development, final = replay(artifacts)
    metadata = {g["id"]: g for g in drafts + repairs}
    contexts = context_inventory(next(t for t in tasks if t["id"] == "01"))
    transitions, changes = [], []
    for formula in results:
        checks = formula["checks"]
        strict = partition_states(checks)
        alternate = strict
        if formula["task"] == "01":
            rescored = []
            for cell in checks:
                ctx = contexts[cell["case"], cell["scope"]]
                state = alternate_state("01", cell, ctx["transactions"])
                rescored.append({**cell, "state": state})
                if state != cell["state"]:
                    changes.append({"formula_id": formula["id"], **cell, **ctx, "alternate_state": state})
            alternate = partition_states(rescored)
        gen = metadata[formula["id"]]
        transitions.append({"id": gen["id"], "model": gen["model"], "task": gen["task"],
                            "arm": gen.get("arm", "initial"), "parent": gen.get("parent"),
                            "strict": strict, "alternate": alternate})

    focused = [r for r in transitions if r["task"] == "01"]
    # Repair generation is frozen. Under the alternate rule some parents need no feedback.
    now_pass = {r["id"] for r in focused if r["arm"] == "initial"
                and r["strict"]["development"] != "pass" and r["alternate"]["development"] == "pass"}
    return {
        "audit_schema_version": 1, "study_version": STUDY_VERSION,
        "development_input_sha256": development["input_sha256"], "final_input_sha256": final["input_sha256"],
        "whole_study": {
            "initial": count_formulas([r for r in transitions if r["arm"] == "initial"]),
            "repairs": count_formulas([r for r in transitions if r["arm"] != "initial"])},
        "task01_by_arm": {arm: count_formulas([r for r in focused if r["arm"] == arm]) for arm in ARM_NAMES},
        "task01_formulas": focused,
        "changed_cells": changes,
        "changed_cells_by_split": dict(Counter(row["split"] for row in changes)),
        "repairs_with_already_passing_parent": [r["id"] for r in focused if r["parent"] in now_pass],
    }


def markdown(data):
    scopes = {"development": "开发", "heldout": "留出", "all": "全部"}
    def counts_line(label, counts):
        cells = [f"{counts[k]['strict']} → {counts[k]['alternate']}" for k in PARTITIONS]
        return "| " + " | ".join([label, str(counts["n"]), *cells]) + " |"

    lines = ["# 空门店显示口径的敏感性分析", "",
             f"冻结研究 v{data['study_version']} · 审计格式 {data['audit_schema_version']}", "",
             "第 01 题要求计算不同购买客户数，题面未规定没有交易时显示 0 还是 BLANK。"
             "此处使用同一批原生引擎观察，比较两种计分规则。原规则要求 0。备选规则额外接受 BLANK，"
             "仅限第 01 题成交记录为 0 行且参考值为 0 的筛选范围。每个范围的记录数由 Sales 账本和筛选条件重新计算。"
             "如果引擎报错，两种规则均计为错误。", "",
             "表中箭头表示从原规则改用备选规则后，该分区所有格都通过的公式数。开发区包括 base、dev、probe，留出区为 heldout。", "",
             "| 样本 | 公式数 | 开发全过 | 留出全过 | 全部格通过 |", "| --- | ---: | ---: | ---: | ---: |"]
    for stage, title in (("initial", "全题库初稿"), ("repairs", "全题库已采集修订")):
        lines.append(counts_line(title, data["whole_study"][stage]))
    for arm, counts in data["task01_by_arm"].items():
        lines.append(counts_line("第 01 题 · " + ARM_NAMES[arm], counts))

    lines += ["", "## 逐公式核查", "",
              "| 公式 | 开发状态 | 留出状态 | 全部状态 |", "| --- | --- | --- | --- |"]
    for row in data["task01_formulas"]:
        cells = []
        for key in scopes:
            old = STATE_NAMES[row["strict"][key]]
            new = STATE_NAMES[row["alternate"][key]]
            cells.append(old if old == new else f"{old} → {new}")
        lines.append("| " + " | ".join([f"`{row['id']}`", *cells]) + " |")

    changes = data["changed_cells"]
    visible = sum(c["split"] != "heldout" for c in changes)
    unique = len({(c["case"], c["scope"]) for c in changes})
    lines += ["", f"共有 {len(changes)} 个“公式 × 账本 × 筛选”格改变判定，其中开发 {visible} 格、留出 {len(changes)-visible} 格。"
              f"这些改变涉及 {unique} 个不同的“账本 × 筛选”组合。逐格交易行数、原生值和状态记录在同目录的 audit.json。", "",
              "## 修订结果的解释", "",
              f"原实验在严格口径下决定是否邀请模型修订。如果一开始采用备选规则，"
              f"现有修订中有 {len(data['repairs_with_already_passing_parent'])} 条的初稿已经通过开发检查。"
              "表中的修订通过数表示对已采集文本的重新评分。重新执行修复策略会改变入组样本，修复效果需要另行实验。", ""]
    return "\n".join(lines)


def write_report(out, data):
    # Render both files before reserving the new directory. A second caller cannot
    # claim the same directory, even if both finish their replay at the same time.
    files = {"audit.json": json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
             "audit.md": markdown(data)}
    out.mkdir(parents=True, exist_ok=False)
    created = []
    try:
        for name, body in files.items():
            path = out / name
            with path.open("x", encoding="utf-8", newline="\n") as handle:
                created.append(path)
                handle.write(body)
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        if not any(out.iterdir()):
            out.rmdir()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="A new directory for audit.json and audit.md")
    parser.add_argument("--artifacts", default=ARTIFACTS, type=Path, help="Frozen study recordings")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output already exists. Choose a new directory.")
    try:
        write_report(args.out, audit(args.artifacts))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"Audit failed: {error}\n")
    print(args.out / "audit.md")


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    main()

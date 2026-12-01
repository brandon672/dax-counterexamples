"""Compute descriptive tables, failure evidence, and a reproducible manuscript."""
from collections import Counter
from statistics import mean
import random

from experiment import fact_rows, row_count, short_filters, split_state

VERSION = "1.0.0"


def screening(data, results, budget=4, seeds=31):
    """Simulated observation budget; no strategy can consult answer values to rank cells."""
    definitions = {t["id"]: t for t in data}
    outcomes = {k: [] for k in ("fixed", "data", "scope", "joint", "random")}
    for item in results:
        if not item["id"].startswith("initial-"):
            continue
        public = [c for c in item["checks"] if c["split"] != "heldout"]
        if any(c["state"] == "error" for c in public):
            continue
        grid = {(c["case"], c["scope"]): c for c in public}
        task = definitions[item["task"]]
        base, dev, probes = [], [], []
        defaults = []
        for c in task["cases"]:
            if c["split"] == "heldout":
                continue
            cells = [grid[c["id"], s["id"]] for s in c["scopes"]]
            if c["split"] == "base":
                base.extend(cells)
            elif c["split"] == "dev":
                dev.extend(cells)
                defaults.append(cells[0])
            elif c["split"] == "probe":
                probes.extend(cells[1:] + cells[:1])
                defaults.append(cells[0])
        fixed = [base[0], dev[-1], base[-1], dev[0]] + base + dev
        joint = [dev[-1], probes[0] if probes else dev[0], base[0], dev[0]] + probes + dev + base
        plans = {"fixed": [fixed], "scope": [base], "data": [[base[0]] + defaults],
                 "joint": [joint], "random": [random.Random(seed).sample(public, min(budget, len(public)))
                                             for seed in range(seeds)]}
        for name, repeats in plans.items():
            found, spent = [], []
            for plan in repeats:
                distinct = list(dict.fromkeys((c["case"], c["scope"]) for c in plan))[:budget]
                found.append(int(any(grid[k]["state"] == "mismatch" for k in distinct)))
                spent.append(len(distinct))
            outcomes[name].append((mean(found), mean(spent)))
    return [{"method": name, "eligible": len(counts), "mean_found": sum(a for a, _ in counts),
             "budget": budget, "runs": seeds if name == "random" else 1,
             "average_checks": mean(b for _, b in counts) if counts else 0}
            for name, counts in outcomes.items()]


def evidence(task, checks):
    failed = [c for c in checks if c["state"] != "pass"]
    if not failed:
        return None
    cases = {c["id"]: c for c in task["cases"]}
    selected = min(failed, key=lambda c: (
        c["split"] == "heldout", c["state"] == "error", row_count(cases[c["case"]]),
        c["case"], c["scope"]))
    case = cases[selected["case"]]
    scope = next(s for s in case["scopes"] if s["id"] == selected["scope"])
    return {**selected, "change": case["change"], "filters": short_filters(scope),
            "rows": fact_rows(case)}


def tabulate(items, field):
    rows = []
    for key in dict.fromkeys(f[field] for f in items):
        group = [f for f in items if f[field] == key]
        rows.append({field: key, "n": len(group),
                     **{s+"_pass": sum(f["states"][s] == "pass" for f in group)
                        for s in ("visible", "heldout", "all")}})
    return rows


def summary(data, drafts, repairs, reports, record, mode="study"):
    gens = {g["id"]: g for g in drafts + repairs}
    tasks = {t["id"]: t for t in data}
    formulas = []
    for r in reports:
        g = gens[r["id"]]
        arm = g.get("arm", "initial" if mode == "study" else "user")
        checks = r["checks"]
        states = {"all": split_state(checks),
                  "visible": split_state([c for c in checks if c["split"] != "heldout"]),
                  "heldout": split_state([c for c in checks if c["split"] == "heldout"])}
        formulas.append({**r, "raw": g.get("raw", ""), "arm": arm, "states": states,
                         "feedback": g.get("feedback", ""), "parent": g.get("parent"),
                         "generation": {k: g[k] for k in ("status", "finish_reason", "usage", "elapsed_seconds") if k in g},
                         "witness": evidence(tasks[r["task"]], checks)})
    initials = [f for f in formulas if f["arm"] in ("initial", "user")]
    further = [f for f in formulas if f["arm"] not in ("initial", "user")]
    result = record["result"]
    return {"version": VERSION, "mode": mode, "engine": result["engine"], "version_engine": result["version"],
            "recorded_utc": record["recorded_utc"], "input_sha256": record["input_sha256"],
            "models": list(dict.fromkeys(g["model"] for g in drafts)),
            "tasks": [{k: t[k] for k in ("id", "title", "family", "prompt")} for t in data],
            "overview": {"num_tasks": len(data), "num_initial": len(initials), "num_repair": len(further),
                         "ledgers": dict(Counter(c["split"] for t in data for c in t["cases"])),
                         "initial_hidden_pass": sum(f["states"]["heldout"] == "pass" for f in initials),
                         "calibration_cells": sum(c["formula"].startswith("gold-") for c in result["cells"])},
            "by_model": tabulate(initials, "model"), "repair_table": tabulate(further, "arm"),
            "formulas": formulas, "search": screening(data, reports) if mode == "study" else [],
            "engine_errors": len(result.get("errors", []))}


def paper(s):
    o = s["overview"]
    first = [f for f in s["formulas"] if f["arm"] == "initial"]
    counts = Counter(f["states"]["visible"] for f in first)
    semantic = [f for f in s["formulas"] if f["arm"] == "compact"]
    other = {(f["parent"], f["arm"]): f for f in s["formulas"] if f["parent"]}
    wins = losses = tied = 0
    for f in semantic:
        a = f["states"]["heldout"] == "pass"
        b = other[(f["parent"], "ordinary")]["states"]["heldout"] == "pass"
        wins += int(a and not b)
        losses += int(b and not a)
        tied += int(a == b)
    lines = [
        "# 可重放的交易反例如何帮助修复 DAX 度量值？",
        "", "双模型小样本实证报告 · 软件与数据版本 " + s["version"], "",
        "## 摘要", "",
        f"我们在 4 类业务的 {o['num_tasks']} 个独立任务上，对两个量化指令模型各采集一次初稿。"
        f"{o['num_initial']} 条初稿中，{o['initial_hidden_pass']} 条通过全部留出场景。"
        f"按公开检查将初稿分为全过 {counts['pass']} 条、存在数值差异 {counts['mismatch']} 条和存在执行或格式错误 {counts['error']} 条。"
        f"对开发集中的问题进行一次修复，共得到 {o['num_repair']} 份修订。"
        f"在获得三种数值反馈的共同样本上，与普通数值反馈相比，短反例在留出测试上的独占成功为 {wins}，反向为 {losses}，同结果为 {tied}。"
        "研究提供失败与无改善的完整记录，统计单位是模型与题目的组合。", "",
        "## 1　问题与已有工作", "",
        "筛选上下文决定 DAX 度量的实际数值。一次看似正确的总计可能掩盖日期关系、跨店去重或退款归属错误。"
        "我们研究在小型合成账本中找到的具体数值差异，能否帮助生成模型通过另一批账本上的测试。"
        "DAXBench 已用多个真实引擎探针评估生成的 DAX，dax-parity 将语义模型的结果与独立 SQL 逐格核对。"
        "关系数据库研究也用多数据库测试和执行反馈检查生成代码。本研究聚焦同一候选的成对交易与上下文测试及下一轮修订。"
        " [DAXBench](https://www.daxbench.com/methodology) · [dax-parity](https://github.com/jmnzcn/dax-parity) · "
        "[Distilled Test Suites](https://aclanthology.org/2020.emnlp-main.29/) · [SQLDriller](https://github.com/SJTU-IPADS/SQLDriller)", "",
        "## 2　数据与方法", "",
        "客户去重、回款、毛利率和退款各三题。每题有一份基准账本、人工指定的边界改动和两份另行编写的留出账本。"
        "在首个开发布局的叶事实表上预先形成有限的删行序列，最多三个额外账本，并保留原筛选。"
        "独立 Python 业务计算与参考 DAX 逐格核对，二者不一致即中止评估。空白和零分别判分，数值使用绝对和相对容差 1e−8。"
        f"本次核对的参考单元格为 {o['calibration_cells']} 个。原生引擎为 {s['engine']}，版本 {s['version_engine']}。", "",
        "两模型收到相同的中文题面。解析器只抽取单个代码块和可选的度量名，保留原回答、截断状态和程序错误。"
        "初稿生成和修复均在本地执行，使用的文件版本、权重校验值和推理参数见随仓库交付的清单。"
        "有公开数值差异的候选收到普通反馈、随机有效反例和短反例三种处理，各有一次修订机会。"
        "普通反馈包含与短反例相同的筛选与期望/实值；其余两组均提供交易行。选择短反例时依次最小化已观测失败中的交易行数、筛选数和序列化长度。"
        "三组共用 1100 字符反馈上限，实际长度可以不同。只有执行或格式失败时，单独给予一次诊断反馈。"
        "执行诊断为去除主机与输入敏感信息的概括文本，通常不能定位到错列或错函数。"
        "整个候选反例池在选择反馈前完成执行，因此反馈形式比较的搜索成本共享。留出评估使用另行编写的账本，复用该题既定筛选。留出交易及其计算结果均未用于反馈。", "",
        "## 3　初稿与一次修复", "",
        "| 模型 | 初稿数 | 公开检查全过 | 留出全过 | 所有检查全过 |","|---|---:|---:|---:|---:|",
    ]
    for row in s["by_model"]:
        lines.append(f"| {row['model']} | {row['n']} | {row['visible_pass']} | {row['heldout_pass']} | {row['all_pass']} |")
    lines += ["", "| 反馈组 | 修订数 | 公开检查全过 | 留出全过 | 所有检查全过 |","|---|---:|---:|---:|---:|"]
    for row in s["repair_table"]:
        lines.append(f"| {row['arm']} | {row['n']} | {row['visible_pass']} | {row['heldout_pass']} | {row['all_pass']} |")
    lines += ["", "ordinary、random 与 compact 在同一组初稿上比较。compiler 组来自另一个子集。“所有检查全过”要求原先公开问题也消失。", "",
              "### 同一初稿修订前后的局部变化", "",
              "逐条比较同题留出检查中通过的格数。每一行按候选计数，同一交易账本内多个格不独立。格数相同也可能是通过的格发生了变化。", "",
              "| 反馈 | 通过格数增加 | 不变 | 减少 |", "|---|---:|---:|---:|"]
    indexed = {f["id"]:f for f in first}
    def heldout_success(f):
        return sum(c["split"]=="heldout" and c["state"]=="pass" for c in f["checks"])
    for arm in ("ordinary", "random", "compact", "compiler"):
        changes = [heldout_success(f) - heldout_success(indexed[f["parent"]]) for f in s["formulas"] if f["arm"] == arm]
        if changes:
            lines.append(f"| {arm} | {sum(v>0 for v in changes)} | {changes.count(0)} | {sum(v<0 for v in changes)} |")
    lines += ["",
              "### 题面歧义的敏感性检查", "",
              "题 01 的冻结提示要求计算去重人数，未明确空门店显示 0 还是 BLANK，严格参考选择 0。"
              "对于只在此处与参考不同的公式，两种显示约定会影响判分。以下事后敏感性分析剔除整道题，保留冻结主分析及所有原始回答。", "",
              "| 剔除题 01 后 | 候选数 | 留出全过 | 所有检查全过 |", "|---|---:|---:|---:|"]
    for arm in ("initial", "ordinary", "random", "compact", "compiler"):
        kept = [f for f in s["formulas"] if f["task"] != "01" and f["arm"] == arm]
        if kept:
            lines.append(f"| {arm} | {len(kept)} | {sum(f['states']['heldout']=='pass' for f in kept)} | {sum(f['states']['all']=='pass' for f in kept)} |")
    lines += ["",
              "### 可追溯的个例", ""]
    stories = []
    for task_id, kind in (("01", "blank"), ("11", "numeric")):
        for f in first:
            if f["task"] == task_id:
                w = next((c for c in f["checks"] if c["split"] == "base" and c["state"] == "mismatch"
                          and ((c["actual"] is None) if kind == "blank" else
                               c["actual"] is not None and c["expected"] is not None)), None)
                if w is not None:
                    stories.append((f, w))
                    break
    lines.append("以下选取空门店显示和退款订单率各一例，展示两种不同的差异。完整候选均列在交互报告中。")
    lines.append("")
    for f, w in stories:
        fmt = lambda v: "BLANK" if v is None else str(v)
        title = next(t["title"] for t in s["tasks"] if t["id"] == f["task"])
        revisions = [arm + " " + {"pass":"全过", "mismatch":"有数值差异", "error":"有执行错误"}[other[f["id"], arm]["states"]["heldout"]]
                     for arm in ("ordinary", "random", "compact") if (f["id"], arm) in other]
        followup = "。同题修订的留出结果分别为 " + "、".join(revisions) if revisions else ""
        lines.append(f"- {title}（{f['model']}，题 {f['task']}）。在 `{w['case']}` 的 `{w['scope']}` 视图中，期望 {fmt(w['expected'])}，实得 {fmt(w['actual'])}{followup}。")
    if not stories:
        lines.append("本次没有同时具有数值差异与可显示交易证据的初稿。")
    lines += ["", "### 生成与反馈成本", "",
              "下表把初稿和修复分开计算。字符数按反馈正文计，token 和耗时来自本地服务的实际调用。耗时不包含下载、模型载入和 DAX 执行。", "",
              "| 阶段 | 生成数 | 达到输出上限 | 输入 tokens | 输出 tokens | 推理秒数 | 平均反馈字符 |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for arm in ("initial", "ordinary", "random", "compact", "compiler"):
        group = [f for f in s["formulas"] if f["arm"] == arm]
        if not group:
            continue
        telemetry = [f["generation"] for f in group]
        prompt_tokens = sum(r["usage"]["prompt_tokens"] for r in telemetry)
        out_tokens = sum(r["usage"]["completion_tokens"] for r in telemetry)
        seconds = sum(r["elapsed_seconds"] for r in telemetry)
        limited = sum(r["status"] == "truncated" for r in telemetry)
        length = mean(len(f["feedback"]) for f in group)
        lines.append(f"| {arm} | {len(group)} | {limited} | {prompt_tokens} | {out_tokens} | {seconds:.1f} | {length:.1f} |")
    lines += ["",
              "## 4　有限预算的错误发现", "",
              "下表在相同的已记录结果上重放测试选择，每个策略最多读取 4 个单元格。只纳入开发区没有执行错误的初稿。固定组使用预选的基准与边界位置；"
              "数据组保持每本账的默认视图；筛选组固定基准账本；联合组交错选取改动账本及上下文。随机组报告 31 个固定种子的平均值。"
              "表中是发现至少一个差异的初稿数，同一错式不会因多个失败单元格而重复计数。", "",
              "| 策略 | 可比较初稿 | 检出初稿数（随机为均值） | 平均查看单元格 |","|---|---:|---:|---:|"]
    for row in s["search"]:
        lines.append(f"| {row['method']} | {row['eligible']} | {row['mean_found']:.2f} | {row['average_checks']:.2f} |")
    lines += ["", "## 5　有效性边界与复现", "",
              "这些结果仅覆盖 12 题、两个特定量化模型、每题一次初稿与每种反馈一次修订。"
              "开发与留出账本共享业务契约，作者编写的 Python 参考与 DAX 金标也可能共享口径误解；手算锚点提供了额外检查。"
              "本次没有独立业务专家评审、真实企业数据、模型训练或跨企业前瞻验证。小样本及相同题目上的关联使简单逐格显著性检验不适用。"
              "留出只检验对新账本的迁移。筛选由模型查询施加，未测试新的筛选模板、矩阵分组、钻取和行级安全。缩减仅在预先定义的删行序列上比较，不能推出全局最小性。"
              "上述表格支持描述本次运行，无法据此保证短反例普遍优于普通反馈。", "",
              "在仓库根目录运行 `python bench.py reproduce --out runs/rebuilt` 可从原始模型回答与引擎记录重建表格、逐格结果和交互式报告。"
              "模型权重、原生引擎与原始运行时间分别记录；离线复算无需重新下载模型。", ""]
    return "\n".join(lines)

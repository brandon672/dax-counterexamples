"""离线研究报告。模型的原回答、DAX、交易字段与错误消息均作为纯文本显示。"""

from collections import Counter
from html import escape
from pathlib import Path
import re


ASSETS = Path(__file__).resolve().parent / "web_assets"
STATES = {"pass": "通过", "mismatch": "数值不符", "error": "执行错误", "unobserved": "未观测"}
ARMS = {"initial": "初始生成", "ordinary": "数值反馈", "random": "随机反例", "compact": "紧凑反例",
        "compiler": "编译反馈", "user": "用户提交"}
SPLITS = {"base": "基准", "dev": "开发", "probe": "缩减探查", "heldout": "留出"}


def h(value):
    safe = escape(str(value), quote=True)
    # Preserve the model's line endings and indentation when users copy a response.
    return re.sub(r"[ \t]+(?=\r?\n|$)",
                  lambda m: "".join(f"&#{ord(ch)};" for ch in m.group()), safe)


def pretty(value):
    return '<span class="blank">BLANK</span>' if value is None else h(value)


def status(key):
    code = key if key in STATES else "unobserved"
    return f'<span class="status {code}"><i aria-hidden="true"></i>{STATES[code]}</span>'


def matrix(headers, rows, label):
    head = "".join(f'<th scope="col">{h(title)}</th>' for title in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return (f'<div class="table-scroll" tabindex="0" role="region" aria-label="{h(label)}"><table>'
            f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>")


def model_label(value):
    return {"qwen-coder-7b": "Qwen2.5-Coder-7B-Instruct", "phi4-mini": "Phi-4-mini-instruct", "user": "用户"}.get(value, str(value))


def frac(passed, total):
    return f'<span class="fraction">{h(passed)}<small> / {h(total)}</small></span>'


def rate(passed, total):
    width = min(100, max(0, passed * 100 / total)) if isinstance(total, (float, int)) and total else 0
    return f'<div class="rate">{frac(passed, total)}<span class="track" aria-hidden="true"><i style="width:{width:.3f}%"></i></span></div>'


def stat(value, label):
    return f'<div class="stat"><strong>{h(value)}</strong><span>{h(label)}</span></div>'


def section(heading, intro, body, ident=""):
    key = f' id="{ident}"' if ident else ""
    return f'<section class="panel"{key}><h2>{h(heading)}</h2><p class="caption">{h(intro)}</p>{body}</section>'


def study_tables(summary):
    output = []
    by_model = summary.get("by_model", [])
    rows = []
    for m in by_model:
        rows.append([f'<b>{h(model_label(m["model"]))}</b>', str(m["n"]),
                     *(rate(m.get(key, 0), m["n"]) for key in ("visible_pass", "heldout_pass", "all_pass"))])
    if rows:
        output.append(section("模型初稿", "分子为相应检查全部通过的初始公式数，分母为该模型提交的初始公式数。",
                              matrix(["模型", "初稿数", "可见检查", "留出检查", "全部检查"], rows, "模型初稿通过数量"), "models"))
    repairs = summary.get("repair_table", [])
    if repairs:
        rows = [[f'<b>{h(ARMS.get(r["arm"], r["arm"]))}</b>', h(r["n"]),
                 *(frac(r.get(key, 0), r["n"]) for key in ("visible_pass", "heldout_pass", "all_pass"))] for r in repairs]
        output.append(section("反馈后的修复", "分母为实际进入该反馈条件的候选数。各条件可能包含不同的题目或模型。",
                              matrix(["反馈条件", "候选数", "可见通过", "留出通过", "全部通过"], rows, "修复结果")))
    search = summary.get("search", [])
    if search:
        method_names = {"fixed": "固定顺序", "data": "仅变交易", "scope": "仅变切片", "joint": "交易与切片联合", "random": "随机抽取"}
        rows = [[h(method_names.get(s["method"], s["method"])), h(s["eligible"]), h(s["budget"]), h(s["runs"]),
                 h(round(s["mean_found"], 3)) if isinstance(s.get("mean_found"), float) else h(s.get("mean_found", "—"))]
                for s in search]
        output.append(section("反例搜索", "在同等预算下统计检出数值差异的初稿数。仅纳入可见检查均可执行的初稿，随机抽取按多次运行取平均。", matrix(
            ["搜索方法", "符合条件的初稿", "单次预算（格）", "运行次数", "平均检出初稿数"], rows, "反例搜索对照")))
    return "".join(output)


def filter_description(filters):
    if not filters:
        return '<span class="muted">无附加筛选</span>'
    parts = []
    for entry in filters:
        if isinstance(entry, dict):
            name = f'{entry.get("table", "")}[{entry.get("column", "")}]'
            values = entry.get("values", [])
        elif isinstance(entry, (list, tuple)) and len(entry) == 2:
            name, values = entry
        else:
            parts.append(h(entry))
            continue
        if not isinstance(values, (list, tuple)):
            values = [values]
        rendered = "、".join(pretty(v) for v in values) or "空集"
        parts.append(f'<code>{h(name)}</code> ∈ {rendered}')
    return "<br>".join(parts)


def actual_value(row):
    if row.get("error") or row.get("state") == "error":
        return '<span class="error-text">无返回值</span>'
    if row.get("state") == "unobserved" or "actual" not in row:
        return '<span class="muted">未观测</span>'
    return pretty(row["actual"])


def witness_view(w):
    if not w:
        return ""
    parts = [f'<section class="witness"><h4>定位到的反例</h4><p>{h(w.get("change") or w["case"])}</p>',
             f'<dl class="facts"><dt>场景 / 切片</dt><dd>{h(w["case"])} / {h(w["scope"])}</dd>',
             f'<dt>数据划分</dt><dd>{h(SPLITS.get(w.get("split"), w.get("split", "—")))}</dd>',
             f'<dt>筛选条件</dt><dd>{filter_description(w.get("filters"))}</dd>',
             f'<dt>业务期望</dt><dd>{pretty(w.get("expected"))}</dd>',
             f'<dt>引擎返回</dt><dd>{actual_value(w)}</dd></dl>']
    if w.get("error"):
        parts.append(f'<p class="diagnostic">{h(w["error"])}</p>')
    tables = w.get("rows") or {}
    for name, records in tables.items():
        parts.append(f'<details class="inner"><summary>{h(name)} 交易记录 · {len(records)} 行</summary>')
        if records:
            cols = list(dict.fromkeys(k for row in records for k in row))
            parts.append(matrix(cols, [[pretty(row.get(k)) for k in cols] for row in records], str(name)))
        else:
            parts.append('<p class="muted">该表没有交易记录。</p>')
        parts.append("</details>")
    parts.append("</section>")
    return "".join(parts)


def checks_view(checks):
    if not checks:
        return '<p class="muted">当前记录未包含逐格结果。</p>'
    rows = []
    for c in checks:
        state = c.get("state", "unobserved")
        info = '<p class="diagnostic">' + h(c["error"]) + "</p>" if c.get("error") else ""
        fields = [h(SPLITS.get(c.get("split"), c.get("split", "—"))), h(c.get("case", "—")), h(c.get("scope", "—")),
                  pretty(c.get("expected")), actual_value(c), status(state) + info]
        rows.append(f'<tr data-cell-state="{h(state)}">' + "".join(f"<td>{v}</td>" for v in fields) + "</tr>")
    headers = "".join(f'<th scope="col">{label}</th>' for label in ("划分", "场景", "切片", "期望", "实际", "结果"))
    return (f'<details class="inner checks"><summary>逐格执行结果 · {len(checks)} 格</summary>'
            '<label class="compact-select">显示 <select class="check-filter"><option value="all">全部结果</option>'
            '<option value="failed">仅数值不符或执行错误</option></select></label>'
            f'<div class="table-scroll" tabindex="0" role="region" aria-label="逐格执行结果"><table>'
            f'<thead><tr>{headers}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            '<p class="check-empty muted" hidden>此公式没有数值不符或执行错误的记录。</p></details>')


def details_for_formula(row, task, candidate, parent):
    states = row.get("states", {})
    checks = row.get("checks", [])
    counts = Counter(c.get("state") for c in checks)
    source = ARMS.get(row.get("arm"), row.get("arm") or "候选")
    label = task.get("title", row.get("task", "未命名任务"))
    attributes = " ".join(f'data-{k}="{h(v)}"' for k, v in {
        "task": row.get("task", ""), "model": row.get("model", ""), "arm": row.get("arm", ""),
        "state": states.get("all", "unobserved")}.items())
    meta = h(source) if candidate and row.get("model") == "user" else f'{h(model_label(row.get("model", "")))} · {h(source)}'
    summary = (f'<summary><span class="row-name"><span class="row-id">{h(row.get("task", ""))}</span>'
               f'<span><b>{h(label)}</b><small>{meta}</small></span></span>'
               f'<span class="row-status">{status(states.get("all", "unobserved"))}<i class="chevron"></i></span></summary>')
    breakdown = " ".join(f'<span>{name} {status(states.get(key, "unobserved"))}</span>' for key, name in
                         (("visible", "可见"), ("heldout", "留出")))
    parts = [f'<details class="formula" {attributes}{" open" if candidate else ""}>{summary}<div class="formula-content">',
             f'<div class="breakdown">{breakdown}</div>']
    if task.get("prompt"):
        parts.append(f'<details class="inner"><summary>业务题面</summary><p class="prewrap">{h(task["prompt"])}</p></details>')
    parts.append(witness_view(row.get("witness")))
    if not row.get("witness") and (counts["mismatch"] or counts["error"]):
        parts.append('<p class="muted">差异明细见逐格执行结果。</p>')
    expr = row.get("expression") or "未能提取 DAX 表达式。"
    parts.append(f'<details class="inner"{" open" if candidate else ""}><summary>提交的 DAX 公式</summary><pre><code>{h(expr)}</code></pre></details>')
    if parent:
        initial = parent.get("expression") or "未能从初稿提取 DAX 表达式。"
        parts.append(f'<details class="inner"><summary>修复前的初稿</summary><pre><code>{h(initial)}</code></pre></details>')
    if row.get("feedback"):
        parts.append(f'<details class="inner"><summary>本轮收到的反馈</summary><pre>{h(row["feedback"])}</pre></details>')
    if row.get("raw") is not None:
        title = "原始提交" if candidate else "模型原回答"
        parts.append(f'<details class="inner"><summary>{title}</summary><pre>{h(row["raw"])}</pre></details>')
    parts.append(checks_view(checks))
    parts.append(f'<p class="formula-id">记录 ID　<code>{h(row.get("id", ""))}</code></p></div></details>')
    return "".join(parts)


def chooser(name, label, options):
    opts = '<option value="">全部</option>' + "".join(f'<option value="{h(v)}">{h(title)}</option>' for v, title in options)
    return f'<label>{h(label)}<select data-filter="{name}">{opts}</select></label>'


def html_report(summary: dict) -> str:
    """Return a single UTF-8-compatible offline HTML document."""
    candidate = summary.get("mode") == "candidate"
    rows = summary.get("formulas", [])
    task_map = {str(task["id"]): task for task in summary.get("tasks", [])}
    overview = summary.get("overview", {})
    page = "候选公式检查" if candidate else "DAX 度量值实验报告"
    if candidate and rows:
        task = task_map.get(str(rows[0]["task"]), {})
        intro = task.get("title") or "候选公式"
        checks = rows[0].get("checks", [])
        counts = Counter(c.get("state") for c in checks)
        hero = (f'<p>整条公式判定</p><strong>{status(rows[0].get("states", {}).get("all", "unobserved"))}</strong>'
                f'<span>共检查 {len(checks)} 个场景与切片组合</span>')
        numbers = "".join(stat(counts[k], text) for k, text in
                          (("pass", "通过格数"), ("mismatch", "数值不符"), ("error", "执行错误"), ("unobserved", "未观测格数")))
        subtitle = "对照业务参考值与 Power BI 引擎的实际结果，逐格查看公式的计算差异。"
    else:
        intro = page
        n = overview.get("num_initial", sum(r.get("arm") == "initial" for r in rows))
        passed = overview.get("initial_hidden_pass", sum(r.get("arm") == "initial" and r.get("states", {}).get("heldout") == "pass" for r in rows))
        hero = f'<p>初稿通过留出检查</p><strong>{h(passed)}<small> / {h(n)}</small></strong><span>按公式计数 · 全部留出检查格须通过</span>'
        numbers = "".join(stat(v, k) for v, k in [(overview.get("num_tasks", len(task_map)), "业务题目"),
            (n, "初始公式"), (overview.get("num_repair", "—"), "修复公式"), (overview.get("calibration_cells", "—"), "金标校准格数")])
        subtitle = "比较模型初稿与不同反馈条件下的修复结果，追溯每个差异对应的交易和筛选条件。"
    models = list(dict.fromkeys(str(r.get("model", "")) for r in rows))
    arms = list(dict.fromkeys(str(r.get("arm", "")) for r in rows))
    filters = ""
    if not candidate:
        filters = '<div class="filters">' + "".join([
            chooser("task", "业务题目", [(k, k + " · " + str(t.get("title", k))) for k, t in task_map.items()]),
            chooser("model", "来源模型", [(k, model_label(k)) for k in models]), chooser("arm", "生成条件", [(k, ARMS.get(k, k)) for k in arms]),
            chooser("state", "全部检查结果", [("failed", "所有未通过"), *STATES.items()]),
            '<button id="reset" type="button">清空筛选</button>']) + '</div>'
    by_id = {r["id"]: r for r in rows}
    entries = "".join(details_for_formula(r, task_map.get(str(r.get("task")), {}), candidate, by_id.get(r.get("parent"))) for r in rows)
    engine = f'{summary.get("engine", "Tabular")} · {summary.get("version_engine", "—")}'
    style = (ASSETS / "report.css").read_text(encoding="utf-8")
    script = (ASSETS / "report.js").read_text(encoding="utf-8")
    modelling = study_tables(summary) if not candidate else ""
    model_nav = '<a href="#models">模型结果</a>' if not candidate and summary.get("by_model") else ""
    caveat = ("这是小样本描述性实验，指标仅覆盖本次题库、账本与模型快照。留出账本未用于生成修复反馈。"
              if not candidate else "判定范围为本次提供的业务题目、账本和筛选条件。")
    shown = '' if candidate else f'<p class="shown" id="shown" aria-live="polite">显示 {len(rows)} 条公式</p>'
    return f'''<!doctype html><html lang="zh-Hans"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>{h(page)} · DAX 反例实验室</title><style>{style}</style></head><body>
<a class="skip" href="#main">跳到内容</a><header><div class="top"><a class="brand" href="#main"><span class="logo" aria-hidden="true">∑</span>DAX 反例实验室</a>
<nav aria-label="报告导航">{model_nav}<a href="#formulas">公式明细</a></nav></div></header>
<main id="main"><div class="mast"><div><p class="kicker">{'候选检查' if candidate else '研究报告'} <span>／</span> {h(summary.get("version", ""))}</p>
<h1>{h(intro)}</h1><p class="lead">{h(subtitle)}</p></div><div class="hero-result">{hero}</div></div>
<div class="stats">{numbers}</div>{modelling}<section class="panel explorer" id="formulas">
<h2>{'公式与执行明细' if candidate else '公式明细'}</h2><p class="caption">展开公式可查看题面、表达式与逐格结果。BLANK 表示引擎返回空值，数值零显示为 0。</p>
{filters}{shown}<div id="list">{entries}</div>
<p id="empty" class="empty" {'hidden' if rows else ''}>当前条件下没有公式记录。</p></section>
<footer><b>{h(engine)}</b><span>{h(caveat)}</span></footer></main><script>{script}</script></body></html>'''

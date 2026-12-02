"""Offline benchmark report. Recorded responses and native diagnostics are escaped as plain text."""

from collections import Counter
from html import escape
from pathlib import Path
import re

from benchdata.catalog import english_specs


ASSETS = Path(__file__).resolve().parent / "web_assets"
STATES = {"pass": "Pass", "mismatch": "Mismatch", "error": "Execution error", "unobserved": "Unobserved"}
ARMS = {"initial": "Initial draft", "ordinary": "Numeric feedback", "random": "Random counterexample", "compact": "Compact counterexample",
        "compiler": "Compiler feedback", "user": "Submitted measure"}
SPLITS = {"base": "Baseline", "dev": "Development", "probe": "Shrink probes", "heldout": "Held out"}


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
    return {"qwen-coder-7b": "Qwen2.5-Coder-7B-Instruct", "phi4-mini": "Phi-4-mini-instruct", "user": "User"}.get(value, str(value))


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
        output.append(section("Initial drafts by model", "Each fraction counts initial measures that passed every check in that column.",
                              matrix(["Model", "Drafts", "Visible checks", "Held-out checks", "All checks"], rows, "Pass counts by model"), "models"))
    repairs = summary.get("repair_table", [])
    if repairs:
        rows = [[f'<b>{h(ARMS.get(r["arm"], r["arm"]))}</b>', h(r["n"]),
                 *(frac(r.get(key, 0), r["n"]) for key in ("visible_pass", "heldout_pass", "all_pass"))] for r in repairs]
        output.append(section("Repairs by feedback type", "Each denominator counts the measures that received that type of feedback. The task and model mix varies across groups.",
                              matrix(["Feedback type", "Candidates", "Visible passes", "Held-out passes", "Overall passes"], rows, "Repair outcomes")))
    search = summary.get("search", [])
    if search:
        method_names = {"fixed": "Fixed order", "data": "Vary transactions", "scope": "Vary filters", "joint": "Vary transactions and filters", "random": "Random sample"}
        rows = [[h(method_names.get(s["method"], s["method"])), h(s["eligible"]), h(s["budget"]), h(s["runs"]),
                 h(round(s["mean_found"], 3)) if isinstance(s.get("mean_found"), float) else h(s.get("mean_found", "—"))]
                for s in search]
        output.append(section("Counterexample search", "Each method uses the same cell budget. A draft counts when the search finds a numeric mismatch. Only drafts that ran on every visible cell are eligible. Random search is averaged across runs.", matrix(
            ["Search method", "Eligible drafts", "Cells per run", "Runs", "Mean drafts with a mismatch"], rows, "Counterexample search results")))
    return "".join(output)


def filter_description(filters):
    if not filters:
        return '<span class="muted">No additional filters</span>'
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
        rendered = ", ".join(pretty(v) for v in values) or "Empty set"
        parts.append(f'<code>{h(name)}</code> ∈ {rendered}')
    return "<br>".join(parts)


def actual_value(row):
    if row.get("error") or row.get("state") == "error":
        return '<span class="error-text">No value returned</span>'
    if row.get("state") == "unobserved" or "actual" not in row:
        return '<span class="muted">Unobserved</span>'
    return pretty(row["actual"])


def witness_description(witness):
    description = witness.get("change") or witness["case"]
    if description == "公开基准账本":
        return "Public baseline ledger"
    reduced = re.fullmatch(r"从开发账本 (\S+) 的 (\S+) 表保留最后 (\d+)/(\d+) 笔", description)
    if reduced:
        case, table, kept, total = reduced.groups()
        return f"Kept the last {kept} of {total} rows in {table} from development ledger {case}."
    return description


def witness_view(w):
    if not w:
        return ""
    parts = [f'<section class="witness"><h4>Counterexample</h4><p>{h(witness_description(w))}</p>',
             f'<dl class="facts"><dt>Scenario / filter</dt><dd>{h(w["case"])} / {h(w["scope"])}</dd>',
             f'<dt>Split</dt><dd>{h(SPLITS.get(w.get("split"), w.get("split", "—")))}</dd>',
             f'<dt>Filters</dt><dd>{filter_description(w.get("filters"))}</dd>',
             f'<dt>Expected</dt><dd>{pretty(w.get("expected"))}</dd>',
             f'<dt>Engine result</dt><dd>{actual_value(w)}</dd></dl>']
    if w.get("error"):
        parts.append(f'<p class="diagnostic">{h(w["error"])}</p>')
    tables = w.get("rows") or {}
    for name, records in tables.items():
        parts.append(f'<details class="inner"><summary>{h(name)} transactions · {len(records)} rows</summary>')
        if records:
            cols = list(dict.fromkeys(k for row in records for k in row))
            parts.append(matrix(cols, [[pretty(row.get(k)) for k in cols] for row in records], str(name)))
        else:
            parts.append('<p class="muted">This table contains no transactions.</p>')
        parts.append("</details>")
    parts.append("</section>")
    return "".join(parts)


def checks_view(checks):
    if not checks:
        return '<p class="muted">This record has no cell-level results.</p>'
    rows = []
    for c in checks:
        state = c.get("state", "unobserved")
        info = '<p class="diagnostic">' + h(c["error"]) + "</p>" if c.get("error") else ""
        fields = [h(SPLITS.get(c.get("split"), c.get("split", "—"))), h(c.get("case", "—")), h(c.get("scope", "—")),
                  pretty(c.get("expected")), actual_value(c), status(state) + info]
        rows.append(f'<tr data-cell-state="{h(state)}">' + "".join(f"<td>{v}</td>" for v in fields) + "</tr>")
    headers = "".join(f'<th scope="col">{label}</th>' for label in ("Split", "Scenario", "Filter context", "Expected", "Observed", "Result"))
    return (f'<details class="inner checks"><summary>Individual checks · {len(checks)} cells</summary>'
            '<label class="compact-select">Show <select class="check-filter"><option value="all">All results</option>'
            '<option value="failed">Mismatches and errors</option></select></label>'
            f'<div class="table-scroll" tabindex="0" role="region" aria-label="Individual checks"><table>'
            f'<thead><tr>{headers}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            '<p class="check-empty muted" hidden>This measure has no recorded mismatches or execution errors.</p></details>')


def details_for_formula(row, task, candidate, parent):
    states = row.get("states", {})
    checks = row.get("checks", [])
    counts = Counter(c.get("state") for c in checks)
    source = ARMS.get(row.get("arm"), row.get("arm") or "Candidate")
    label = task.get("title", row.get("task", "Untitled task"))
    attributes = " ".join(f'data-{k}="{h(v)}"' for k, v in {
        "task": row.get("task", ""), "model": row.get("model", ""), "arm": row.get("arm", ""),
        "state": states.get("all", "unobserved")}.items())
    meta = h(source) if candidate and row.get("model") == "user" else f'{h(model_label(row.get("model", "")))} · {h(source)}'
    summary = (f'<summary><span class="row-name"><span class="row-id">{h(row.get("task", ""))}</span>'
               f'<span><b>{h(label)}</b><small>{meta}</small></span></span>'
               f'<span class="row-status">{status(states.get("all", "unobserved"))}<i class="chevron"></i></span></summary>')
    breakdown = " ".join(f'<span>{name} {status(states.get(key, "unobserved"))}</span>' for key, name in
                         (("visible", "Visible"), ("heldout", "Held out")))
    parts = [f'<details class="formula" {attributes}{" open" if candidate else ""}>{summary}<div class="formula-content">',
             f'<div class="breakdown">{breakdown}</div>']
    if task.get("prompt"):
        parts.append(f'<details class="inner"><summary>Business task (English translation)</summary><p class="prewrap">{h(task["prompt"])}</p></details>')
    if task.get("original_prompt"):
        parts.append(f'<details class="inner"><summary>Original task sent to the model</summary><p class="prewrap">{h(task["original_prompt"])}</p></details>')
    parts.append(witness_view(row.get("witness")))
    if not row.get("witness") and (counts["mismatch"] or counts["error"]):
        parts.append('<p class="muted">See individual checks for the observed differences.</p>')
    expr = row.get("expression") or "No DAX expression could be extracted."
    parts.append(f'<details class="inner"{" open" if candidate else ""}><summary>Submitted DAX measure</summary><pre><code>{h(expr)}</code></pre></details>')
    if parent:
        initial = parent.get("expression") or "No DAX expression could be extracted from the initial draft."
        parts.append(f'<details class="inner"><summary>Initial draft before repair</summary><pre><code>{h(initial)}</code></pre></details>')
    if row.get("feedback"):
        parts.append(f'<details class="inner"><summary>Feedback sent to the model (original)</summary><pre>{h(row["feedback"])}</pre></details>')
    if row.get("raw") is not None:
        title = "Original submission" if candidate else "Original model response"
        parts.append(f'<details class="inner"><summary>{title}</summary><pre>{h(row["raw"])}</pre></details>')
    parts.append(checks_view(checks))
    parts.append(f'<p class="formula-id">Record ID · <code>{h(row.get("id", ""))}</code></p></div></details>')
    return "".join(parts)


def chooser(name, label, options):
    opts = '<option value="">All</option>' + "".join(f'<option value="{h(v)}">{h(title)}</option>' for v, title in options)
    return f'<label>{h(label)}<select data-filter="{name}">{opts}</select></label>'


def html_report(summary: dict) -> str:
    """Return a single UTF-8-compatible offline HTML document."""
    candidate = summary.get("mode") == "candidate"
    rows = summary.get("formulas", [])
    task_map = {str(task["id"]): task for task in summary.get("tasks", [])}
    for display in english_specs():
        key = display["id"]
        if key in task_map:
            task_map[key] = {**task_map[key], "original_prompt": task_map[key].get("prompt"),
                             "title": display["title"], "prompt": display["prompt"]}
    overview = summary.get("overview", {})
    page = "Candidate measure check" if candidate else "DAX measure benchmark"
    if candidate and rows:
        task = task_map.get(str(rows[0]["task"]), {})
        intro = task.get("title") or "Candidate measure"
        checks = rows[0].get("checks", [])
        counts = Counter(c.get("state") for c in checks)
        hero = (f'<p>Measure result</p><strong>{status(rows[0].get("states", {}).get("all", "unobserved"))}</strong>'
                f'<span>{len(checks)} scenario and filter combinations checked</span>')
        numbers = "".join(stat(counts[k], text) for k, text in
                          (("pass", "Cells passed"), ("mismatch", "Mismatch"), ("error", "Execution error"), ("unobserved", "Unobserved cells")))
        subtitle = "Compare each result from Power BI Desktop with the expected value for the same rows and filter context."
    else:
        intro = page
        n = overview.get("num_initial", sum(r.get("arm") == "initial" for r in rows))
        passed = overview.get("initial_hidden_pass", sum(r.get("arm") == "initial" and r.get("states", {}).get("heldout") == "pass" for r in rows))
        hero = f'<p>Drafts passing held-out checks</p><strong>{h(passed)}<small> / {h(n)}</small></strong><span>A draft passes if every held-out cell passes.</span>'
        numbers = "".join(stat(v, k) for v, k in [(overview.get("num_tasks", len(task_map)), "Tasks"),
            (n, "Initial drafts"), (overview.get("num_repair", "—"), "Repaired measures"), (overview.get("calibration_cells", "—"), "Reference checks")])
        subtitle = "Two models attempted 12 business tasks. Inspect a failing measure to see the transactions, filters, and engine result behind its score."
    models = list(dict.fromkeys(str(r.get("model", "")) for r in rows))
    arms = list(dict.fromkeys(str(r.get("arm", "")) for r in rows))
    filters = ""
    if not candidate:
        filters = '<div class="filters">' + "".join([
            chooser("task", "Tasks", [(k, k + " · " + str(t.get("title", k))) for k, t in task_map.items()]),
            chooser("model", "Model", [(k, model_label(k)) for k in models]), chooser("arm", "Generation condition", [(k, ARMS.get(k, k)) for k in arms]),
            chooser("state", "Overall result", [("failed", "Mismatches and errors"), *STATES.items()]),
            '<button id="reset" type="button">Clear filters</button>']) + '</div>'
    by_id = {r["id"]: r for r in rows}
    entries = "".join(details_for_formula(r, task_map.get(str(r.get("task")), {}), candidate, by_id.get(r.get("parent"))) for r in rows)
    engine = f'{summary.get("engine", "Tabular")} · {summary.get("version_engine", "—")}'
    style = (ASSETS / "report.css").read_text(encoding="utf-8")
    script = (ASSETS / "report.js").read_text(encoding="utf-8")
    modelling = study_tables(summary) if not candidate else ""
    model_nav = '<a href="#models">Model results</a>' if not candidate and summary.get("by_model") else ""
    caveat = ("These counts describe this task set, its ledgers, and the two model snapshots. Repair feedback used visible ledgers only."
              if not candidate else "This result covers the submitted measure on the listed ledgers and filters.")
    shown = '' if candidate else f'<p class="shown" id="shown" aria-live="polite">Showing {len(rows)} measures</p>'
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>{h(page)} · DAX Counterexample Lab</title><style>{style}</style></head><body>
<a class="skip" href="#main">Skip to results</a><header><div class="top"><a class="brand" href="#main"><span class="logo" aria-hidden="true">∑</span>DAX Counterexample Lab</a>
<nav aria-label="Report navigation">{model_nav}<a href="#formulas">Measures</a></nav></div></header>
<main id="main"><div class="mast"><div><p class="kicker">{'Candidate check' if candidate else 'Benchmark report'} <span>/</span> {h(summary.get("version", ""))}</p>
<h1>{h(intro)}</h1><p class="lead">{h(subtitle)}</p></div><div class="hero-result">{hero}</div></div>
<div class="stats">{numbers}</div>{modelling}<section class="panel explorer" id="formulas">
<h2>{'Measure and checks' if candidate else 'Measures'}</h2><p class="caption">Open a measure to see its task, DAX expression, and individual checks. BLANK and 0 are separate engine results.</p>
{filters}{shown}<div id="list">{entries}</div>
<p id="empty" class="empty" {'hidden' if rows else ''}>No measures match these filters.</p></section>
<footer><b>{h(engine)}</b><span>{h(caveat)}</span></footer></main><script>{script}</script></body></html>'''

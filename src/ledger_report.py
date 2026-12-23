"""Print- and keyboard-friendly, self-contained report for a submitted ledger."""
from decimal import Decimal
import json

from lab_paths import ROOT
from bench_report import h, matrix, model_label
from benchdata.catalog import english_specs


STATES = {
    "eligible": "Eligible", "human_disagreement": "Author and references disagree", "reference_error": "Reference DAX error",
    "reference_disagreement": "References disagree", "insufficient": "Insufficient information", "unanswered": "Unanswered",
    "pass": "Pass", "mismatch": "Mismatch", "error": "Execution error", "excluded": "Excluded",
}
ORIGINS = {"unspecified": "Unspecified origin", "project": "Project-authored", "external": "External contributor (self-reported)", "tool": "Tool-generated"}
SEEN = {"yes": "Yes", "no": "No", "unknown": "Unknown"}
KEYS = {"Orders": "OrderID", "P": "PaymentID", "Sales": "LineID"}
TABLES = {"Orders": "Orders", "P": "Receipts", "Sales": "Sales lines"}

STYLE = """
:root{color-scheme:light;--ink:#162c30;--muted:#506568;--green:#07594d;--line:#cbd9d4}
*{box-sizing:border-box}body{margin:0;background:#f3f6f3;color:var(--ink);font:16px/1.57 "Segoe UI","Microsoft YaHei",sans-serif}
main{max-width:1120px;margin:auto;padding:34px 30px 64px}header,section{margin:0 0 28px}header{border-top:5px solid var(--green);padding-top:18px}
h1,h2,h3,p{margin:0 0 .6em}h1{font-size:clamp(1.65rem,4vw,2.5rem);line-height:1.22;overflow-wrap:anywhere}
h2{font-size:1.26rem}h3{font-size:1.02rem}small,.meta,.hint{color:var(--muted)}.meta{font-size:.9rem}
nav{display:flex;flex-wrap:wrap;gap:8px 20px;margin:14px 0}a{color:var(--green)}a:focus-visible,summary:focus-visible,.table-scroll:focus-visible{outline:3px solid #4091a1;outline-offset:2px}
.lead{background:#e3eee7;border-left:3px solid var(--green);padding:12px 16px}.table-scroll{overflow-x:auto;margin:8px 0 16px}
table{border-collapse:collapse;font-size:.93rem;width:100%;background:white;font-variant-numeric:tabular-nums}
td,th{text-align:left;vertical-align:top;padding:9px 12px;border-bottom:1px solid var(--line)}th{background:#e9efeb;color:#234942;white-space:nowrap}
details{border:1px solid var(--line);background:white;margin:8px 0;border-radius:6px;padding:0 14px}
summary{cursor:pointer;padding:10px 0;font-weight:600;overflow-wrap:anywhere}details[open]>summary{border-bottom:1px solid var(--line);margin-bottom:10px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f0f4f1;padding:12px;border-radius:4px;font-size:.87rem}code,.digest{overflow-wrap:anywhere}
.observation{display:block;font-variant-numeric:tabular-nums}.pass,.eligible{color:#125d42}.mismatch,.error,.reference_error,.reference_disagreement,.human_disagreement{color:#933626}
.diagnostic{font-size:.82rem;color:#8a3329;white-space:pre-wrap;overflow-wrap:anywhere}.blank{color:#505c70}.context,.reason{white-space:pre-wrap;overflow-wrap:anywhere}
footer{font-size:.82rem;color:var(--muted);border-top:1px solid var(--line);padding-top:14px}
@media(max-width:640px){main{padding:18px 12px 32px}td,th{padding:7px 8px}.table-scroll{max-width:100%}details{padding:0 10px}}
@media print{body{background:white}main{max-width:none;padding:0}nav{display:none}table{font-size:9pt}.table-scroll{overflow:visible}header{border-top:0}.diagnostic{font-size:8pt}}
"""


def number(value, task):
    if value is None:
        return '<span class="blank">BLANK</span>'
    if task == "07":
        pct = format(Decimal(str(value)) * 100, "f")
        if "." in pct:
            pct = pct.rstrip("0").rstrip(".")
        return h(pct + "%")
    return h(value)


def expectation(expected, task):
    if expected["kind"] in ("insufficient", "unanswered"):
        return h(STATES[expected["kind"]])
    return number(expected["value"], task)


def observation(item, task):
    if item["state"] == "error":
        return f'<span class="error">Execution error</span><div class="diagnostic">{h(item["error"])}</div>'
    return number(item["value"], task)


def history_view(report, translations):
    revisions = []
    for idx, item in enumerate(report["history"], 1):
        draft = item["draft"]
        labels = translations.get(item["digest"], {})
        # The bundled examples show the ledger and its expectations. The lock keeps the full submission.
        fields = {k: draft[k] for k in ("tables", "scopes")} if labels else draft
        payload = json.dumps(fields, indent=2, ensure_ascii=False, allow_nan=False)
        revisions.append(f'<details><summary>Revision {idx} · {h(labels.get(draft["title"], draft["title"]))} · {h(item["digest"][:12])}</summary>'
                         f'<p class="meta digest">Revision SHA-256 · {h(item["digest"])}<br>Parent · {h(item["parent"] or "First revision")}</p>'
                         f'<pre>{h(payload)}</pre></details>')
    return '<section id="revisions"><h2>Locked revisions</h2>' + "".join(revisions) + '</section>'


def rows_view(draft, labels):
    sections = []
    for table, records in draft["tables"].items():
        name = f"{TABLES[table]} · {table} · {len(records)} rows"
        if records:
            cols = list(records[0])
            body = matrix(cols, [[h(labels.get(r[c], r[c])) for c in cols] for r in records], name)
        else:
            body = "<p>This table contains no transactions.</p>"
        sections.append(f'<details><summary>{h(name)}</summary>{body}</details>')
    return '<section id="transactions"><h2>Transactions</h2>' + "".join(sections) + '</section>'


def cell_view(cell, report, expanded, labels):
    task = report["task"]
    scope, expected = cell["scope"], cell["expect"]
    place = f' · {labels.get(scope["store"], scope["store"]) or "All stores"}' if task == "07" else ""
    key = cell["state"]
    title = f'{labels.get(scope["id"], scope["id"])} · {scope["month"]}{place}'
    entries = [["Author’s expectation", expectation(expected, task), h(labels.get(expected["reason"], expected["reason"])) or "—"],
               ["Python reference", number(cell["python"], task), "Calculated directly from the transactions"],
               ["Native DAX reference", observation(cell["native"], task), "Power BI engine"]]
    for source in report["formulas"]:
        item = cell["candidates"][source["id"]]
        score = item["score"]
        entries.append([h(model_label(source["model"])), observation(item, task),
                        f'<strong class="{score}">{STATES[score]}</strong>'])
    # Keys link the scope to rows even when the selected order has several later receipts.
    ids = []
    for table, values in cell["rows"].items():
        joined = ", ".join(map(str, values)) if values else "None"
        ids.append(f'{TABLES[table]} ({KEYS[table]}) · {h(joined)}')
    marker = " open" if expanded else ""
    return (f'<details{marker}><summary>{h(title)} <span class="{key}">{h(STATES[key])}</span></summary>'
            + matrix(["Source", "Result", "Reason or score"], entries, title)
            + '<p class="context">Transaction IDs used by the Python reference<br>' + "<br>".join(ids) + '</p></details>')


def render_report(evaluation):
    report = evaluation
    examples = ROOT / "examples" / "ledgers" / "display.en.json"
    translations = json.loads(examples.read_text(encoding="utf-8"))
    labels = translations.get(report["lock_sha256"], {})
    draft = report["history"][-1]["draft"]
    author = draft["author"]
    info = report["summary"]
    task = report["task"]
    latest = len(report["history"])
    origin = ORIGINS[author["origin"]]
    if labels:
        attribution = f"Synthetic example · {origin}"
    else:
        share = "Sharing permitted" if author["share"] else "Sharing permission not granted"
        attribution = (f'{author["name"] or "Unnamed author"} · {origin} · '
                       f'Saw a relevant example before submission: {SEEN[author["seen"]]} · {share}')
    task_name = "Order cohort receipts" if task == "05" else "Weighted gross margin"
    comparison_rule = ("Receipt amounts are compared as exact integers." if task == "05" else
                       "Margins are compared as ratios with absolute and relative tolerances of 1e-8. The table displays percentages.")
    summary_rows = []
    for src in report["formulas"]:
        counts = info["candidates"][src["id"]]
        summary_rows.append([h(model_label(src["model"])), *(h(counts[k]) for k in ("pass", "mismatch", "error", "excluded"))])
    formulas = [f'<details><summary>Native DAX reference</summary><pre>{h(report["reference_formula"])}</pre></details>']
    for src in report["formulas"]:
        formulas.append(f'<details><summary>{h(model_label(src["model"]))} · Archived initial draft</summary>'
                        f'<pre>{h(src["expression"])}</pre><p class="meta digest">Source file · {h(src["source"])}<br>'
                        f'Candidate ID · {h(src["id"])}<br>Model revision · {h(src["model_revision"])}<br>'
                        f'Response SHA-256 · {h(src["raw_sha256"])}</p></details>')
    totals = " ".join(f'{h(STATES[k])} {v}' for k, v in info["states"].items())
    first_finding = next((i for i, c in enumerate(report["cells"]) if c["state"] != "eligible"
                          or any(v["score"] != "pass" for v in c["candidates"].values())), 0)
    title = h(labels.get(report["title"], report["title"]))
    prompt = next(s["prompt"] for s in english_specs() if s["id"] == task)
    translation_note = ('<p class="meta">The report translates the labels and notes. Revision history shows the original '
                        'transactions and expectations. See <code>lock.json</code> for the full submission.</p>' if labels else '')
    body = [
        f'<header><p class="meta">DAX Counterexample Lab / Ledger review / Task {task} · {task_name}</p><h1>{title}</h1>',
        f'<p class="meta">{h(attribution)} · Revision {latest}</p>',
        '<nav aria-label="Report sections"><a href="#cells">Individual checks</a><a href="#transactions">Transactions</a>'
        '<a href="#formulas">Measures</a><a href="#revisions">Revision history</a></nav></header>', translation_note,
        f'<section><h2>Review summary</h2><p class="lead">{info["scopes"]} filter contexts · {info["eligible"]} eligible · '
        f'{info["excluded"]} excluded.</p><p>{totals}</p>',
        matrix(["Model", "Pass", "Mismatch", "Execution error", "Excluded"], summary_rows, "Results by model and filter context"),
        '<p class="hint">Both models are scored on a cell when the two references and the author’s stated expectation agree on a number or BLANK. '
        f'Evaluation errors are counted separately. {comparison_rule}</p></section>',
        '<section id="cells"><h2>Individual checks</h2>',
        *[cell_view(cell, report, i == first_finding, labels) for i, cell in enumerate(report["cells"])],
        '</section>', rows_view(draft, labels),
        '<section id="formulas"><h2>Measures and business definition</h2>',
        f'<p class="context">{h(prompt)}</p><details><summary>Original task sent to the model</summary>'
        f'<p class="context">{h(report["contract"])}</p></details>', *formulas, '</section>', history_view(report, translations),
        f'<footer><p>{h(report["engine"])} {h(report["engine_version"])} · Recorded {h(report["recorded_utc"])}</p>'
        f'<p class="digest">Lock SHA-256 · {h(report["lock_sha256"])}<br>Request SHA-256 · {h(report["input_sha256"])}</p></footer>',
    ]
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title} · Ledger review</title><style>{STYLE}</style></head><body><main>'
            + "".join(body) + '</main></body></html>\n')

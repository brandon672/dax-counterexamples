"""Render an offline, read-only HTML report from a DAX experiment result."""

import json
import re
from html import escape


KIND_LABELS = {
    "correct": "Reference measure",
    "equivalent": "Equivalent control",
    "mutant": "Faulty control",
    "candidate": "Candidate",
}


def _text(value):
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, indent=2)
    return escape(str(value), quote=True)


def _change(description):
    """Display the descriptions embedded in the frozen prototype request in English."""
    if description == "基准交易记录":
        return "Baseline rows"
    order = re.fullmatch(r"新增订单 (.+)：门店 (.+)、客户 (.+)", description)
    if order:
        return f"Add order {order[1]} at Store {order[2]} for customer {order[3]}"
    receipt = re.fullmatch(r"回款 (.+) 的到账日由 (.+) 改为 (.+)", description)
    if receipt:
        return f"Move payment {receipt[1]} from {receipt[2]} to {receipt[3]}"
    return description


def _value(value):
    if value is None:
        return '<span class="blank" title="DAX blank">BLANK</span>'
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        return _text(int(value))
    return _text(value)


def _different(cell):
    left, right = cell["expected"], cell["actual"]
    if isinstance(left, bool) != isinstance(right, bool):
        return True
    return left != right


def _scope(value):
    if value in ("all", "total"):
        return "Grand total"
    if isinstance(value, str) and value.startswith("store-") and len(value) > 6:
        return f"Store {_text(value[6:])}"
    month = re.fullmatch(r"month-([0-9]{4})-(0[1-9]|1[0-2])", str(value))
    if month:
        return f"{month[1]}-{month[2]}"
    return _text(value)


def _table(headings, rows, caption):
    head = "".join(f'<th scope="col">{title}</th>' for title in headings)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return (
        f'<div class="table-scroll" role="region" aria-label="{_text(caption)}" tabindex="0">'
        f'<table><caption class="sr">{_text(caption)}</caption><thead><tr>{head}</tr></thead>'
        f"<tbody>{body}</tbody></table></div>"
    )


def _row_table(records, caption):
    if not records:
        return '<p class="note">No transactions.</p>'
    columns = list(dict.fromkeys(key for record in records for key in record))
    if not columns:
        return f'<p class="note">{len(records)} empty records.</p>'
    rows = [
        [_value(record[key]) if key in record else '<span class="muted">Field absent</span>' for key in columns]
        for record in records
    ]
    return _table([_text(key) for key in columns], rows, caption)


def _witness_card(result):
    witness = result["witness"]
    scope = witness["scope_id"]
    before = witness.get("rows_before", [])
    after = witness.get("rows_after", [])
    baseline_label = "Baseline transactions"
    compare_rows = []
    # A newly introduced scope need not have a cell in the baseline. Its absence is not a DAX BLANK.
    if any(c["baseline"] and c["scope_id"] == scope for c in result.get("cells", [])):
        compare_rows.append([baseline_label, _value(witness["base_expected"]), _value(witness["base_actual"])])
    compare_rows.append(["Counterexample transactions", _value(witness["expected"]), _value(witness["actual"])])
    comparison = _table(["Ledger", "Expected", "Measure"], compare_rows, "Comparison under the same filter")
    label = KIND_LABELS.get(result["kind"], result["kind"])
    checks = witness.get("removal_checks", [])
    rollback = ""
    if checks:
        status = "Each rollback removes the discrepancy." if witness.get("minimal") else "The discrepancy survives at least one rollback."
        checked_rows = [
            [_text(check["action"]), _value(check["expected"]), _value(check["actual"]),
             "Still differs" if _different(check) else "Matches"]
            for check in checks
        ]
        checked = _table(["Rollback", "Expected", "Observed", "Result"], checked_rows, "Rollback checks")
        rollback = f'<h4>Rollback checks</h4><p class="note">{status}</p>{checked}'
    return (
        '<div class="witness"><div class="witness-head"><h3>A failing case</h3>'
        f'<span class="tag amber">{_text(label)}</span></div>'
        f'<p class="change">{_text(_change(witness["change"]))}</p>'
        f'<p class="meta-line">Filter <strong>{_scope(scope)}</strong>'
        f' <span>·</span> Case <code>{_text(witness["case_id"])}</code></p>'
        f'{comparison}{rollback}<details class="rows"><summary>Measure in this case'
        f'<small>{_text(result["formula_id"])}</small></summary>'
        f'<pre><code>{_text(result["expression"])}</code></pre></details>'
        f'<details class="rows"><summary>Transaction rows'
        f'<small>{len(before)} rows → {len(after)} rows</small></summary>'
        f'<h4>Before</h4>{_row_table(before, "Rows before the change")}'
        f'<h4>After</h4>{_row_table(after, "Rows after the change")}</details></div>'
    )


def _coverage(cells):
    if not cells:
        return '<p class="note">No cells recorded.</p>'
    rows = []
    for cell in cells:
        scenario = _text(cell["case_id"])
        if cell["baseline"]:
            scenario += ' <span class="minor">Baseline</span>'
        scope = _scope(cell["scope_id"])
        if cell["default_scope"]:
            scope += ' <span class="minor">Default</span>'
        result = '<span class="flag fail">Mismatch</span>' if _different(cell) else '<span class="flag pass">Match</span>'
        rows.append([scenario, _text(_change(cell["change"])), scope, _value(cell["expected"]), _value(cell["actual"]), result])
    return _table(["Ledger case", "Change", "Filter", "Expected", "Observed", "Result"], rows, "All checked cells")


def _display_evaluation(item):
    """Use a short label for each archived draft without changing the replay record."""
    if item["kind"] == "candidate" and item["formula_id"] == f'{item["task"]}-codex':
        return dict(item, formula_id=f'{item["task"]}-draft',
                    source="Both drafts came from one model response in a fresh session. The model version was not pinned.")
    return item


def _formula_detail(result, *, inline_witness):
    cells = result.get("cells", [])
    mismatches = sum(_different(cell) for cell in cells)
    state = f"{mismatches} mismatches" if mismatches else ("All checked cells match" if cells else "Unchecked")
    tone = "fail" if mismatches else ("pass" if cells else "")
    label = KIND_LABELS.get(result["kind"], result["kind"])
    source = next((result.get(k) for k in ("model_id", "model_name", "model", "provenance", "source") if result.get(k)), None)
    provenance = f'<p class="meta-line">Source <strong>{_text(source)}</strong></p>' if source else ""
    if result["kind"] == "candidate" and not source:
        provenance = '<p class="note">Candidate source was unspecified.</p>'
    if result.get("witness") and inline_witness:
        witness = _witness_card(result)
    else:
        witness = ""
    cases = len({c["case_id"] for c in cells})
    scopes = len({c["scope_id"] for c in cells})
    return (
        '<details class="formula"><summary>'
        f'<span class="formula-label">{_text(label)} <code>{_text(result["formula_id"])}</code></span>'
        f'<span class="flag {tone}">{state}</span></summary><div class="inside">{provenance}'
        f'<pre><code>{_text(result["expression"])}</code></pre>{witness}'
        f'<details class="coverage"><summary>Inspect every cell'
        f'<small>{cases} cases · {scopes} filters · {len(cells)} cells</small></summary>'
        f'{_coverage(cells)}</details></div></details>'
    )


def _task(index, metadata, results):
    sample = next((r for r in results if r["kind"] == "candidate" and r.get("witness")), None)
    if sample is None:
        sample = next((r for r in results if r.get("witness")), None)
    reference = next((r for r in results if r["kind"] == "correct"), None)
    card = _witness_card(sample) if sample else '<p class="note">No counterexample on the tested inputs.</p>'
    reference_html = ""
    if reference:
        reference_html = (
            '<div class="reference"><h3>Reference measure</h3>'
            f'<pre><code>{_text(reference["expression"])}</code></pre></div>'
        )
    details = "".join(_formula_detail(r, inline_witness=r is not sample) for r in results)
    if not details:
        details = '<p class="note">No measures recorded.</p>'
    return (
        f'<section class="task" id="task-{index}"><div class="task-heading">'
        f'<h2>{_text(metadata["title"])}</h2></div><p class="contract">{_text(metadata["contract"])}</p>'
        f'{card}{reference_html}<h3 class="list-title">Measures <small>{len(results)} measures</small></h3>'
        f'{details}</section>'
    )


_CSS = """
:root{color-scheme:light;--ink:#172f32;--muted:#4c6566;--stroke:#cbd6d0;--paper:#fafaf6;--teal:#135752;--pale:#e5efe9;--amber:#813e1d;--risk:#f8e8d9}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:#edf1eb;font:16px/1.62 Inter,"Segoe UI","Microsoft YaHei UI","PingFang SC",sans-serif}main{max-width:1040px;margin:0 auto;padding:36px 30px 60px}
h1,h2,h3,h4,p{margin:0}h1{font-size:clamp(2rem,5.5vw,3.7rem);line-height:1.12;letter-spacing:-.04em;margin:17px 0 12px}h2{font-size:clamp(1.4rem,3vw,2rem);line-height:1.35;letter-spacing:-.035em}h3{font-size:1.04rem}h4{margin:14px 0 6px}
.hero{padding:32px clamp(20px,5vw,52px) 25px;background:#173e3d;color:#fff;border-radius:14px}.hero p{color:#dfebe5;max-width:48em}.hero .meta-line{color:#dae8e2;margin-top:11px}
.tag,.minor,.flag{display:inline-block;font-size:.78rem;font-weight:650;line-height:1.5}.tag{border-radius:4px;padding:3px 9px;background:var(--pale);color:var(--teal)}.tag.amber{background:var(--risk);color:var(--amber)}.hero .tag{background:#dcece1;color:#214640}
.stats{display:flex;gap:22px 32px;flex-wrap:wrap;border-top:1px solid #63807a;margin:23px 0 0;padding:17px 0 0}.stats div{display:grid;gap:1px}.stats dt{font-size:.78rem;color:#c6d9ce}.stats dd{font:600 1.62rem/1.2 Inter,"Segoe UI",sans-serif;margin:0;font-variant-numeric:tabular-nums}
nav{display:flex;align-items:center;gap:8px 16px;flex-wrap:wrap;margin:16px 0 22px}nav a{color:var(--teal);text-underline-offset:4px;text-decoration-thickness:1px;font-size:.9rem}
.task,.raw{background:var(--paper);border:1px solid var(--stroke);border-radius:12px;padding:clamp(18px,4vw,36px);margin:16px 0;scroll-margin-top:12px}.contract{margin:7px 0 20px;color:var(--muted);white-space:pre-wrap;overflow-wrap:anywhere}
.witness{border:1px solid #dfc8b5;border-left:4px solid #aa653b;background:#fffaf4;border-radius:8px;padding:16px 18px;margin:12px 0 16px}.witness-head,.formula summary,.coverage summary,.rows summary{display:flex;align-items:center;gap:7px 14px;flex-wrap:wrap}.witness-head{justify-content:space-between}.change{margin:10px 0 4px;overflow-wrap:anywhere}.meta-line,.note{color:var(--muted);font-size:.87rem;overflow-wrap:anywhere}.meta-line span{padding:0 4px}.note{margin:8px 0}.meta-line strong{font-weight:600}
.table-scroll{overflow-x:auto;border:1px solid var(--stroke);border-radius:5px;margin:10px 0 6px;background:white}table{border-spacing:0;width:100%;font-size:.86rem;text-align:left}th,td{vertical-align:top;padding:7px 10px;border-bottom:1px solid #e4e8e2;overflow-wrap:anywhere;min-width:3rem}th{color:#3c5753;background:#eff3ed;font-size:.78rem}tr:last-child td{border-bottom:none}td{font-variant-numeric:tabular-nums}.sr{position:absolute;clip:rect(0,0,0,0);width:1px;height:1px;overflow:hidden}
.reference{margin:16px 0 22px}.reference pre{border-left:3px solid #458277}pre{margin:8px 0 14px;padding:12px 15px;background:#edf2ed;border-radius:4px;white-space:pre-wrap;overflow-wrap:anywhere;tab-size:4}code{font-family:"IBM Plex Mono",Consolas,"Liberation Mono",monospace;font-size:.9em}.blank,.minor{color:var(--muted);background:#edf2ed;padding:0 4px;border-radius:3px}.blank{font:600 .8rem/1.4 Consolas,monospace}.list-title{margin-bottom:6px}small{color:var(--muted);font-size:.77rem;font-weight:400}
summary{cursor:pointer;font-weight:600;overflow-wrap:anywhere;list-style:none}summary::-webkit-details-marker{display:none}summary:before{content:"▸";color:var(--teal);margin-right:2px}details[open]>summary:before{content:"▾"}:focus-visible{outline:3px solid #438c83;outline-offset:3px}
.formula{border-top:1px solid var(--stroke)}.formula>summary{padding:11px 0}.formula-label{flex:1 1 9em}.formula-label code{display:inline-block;color:var(--muted);font-size:.78rem;font-weight:400;margin-left:6px}.inside{padding:0 4px 12px 17px}
.coverage,.rows{font-size:.88rem;margin:12px 0 2px}.flag{border-radius:4px;padding:2px 7px}.pass{color:#205a45;background:#e1eee2}.fail{color:#803b1a;background:#f8e5d6}.raw pre{max-height:540px;overflow:auto;margin-bottom:0}.raw{padding-block:16px}.muted{color:var(--muted)}
@media(max-width:600px){main{padding:12px 10px 26px}.hero{padding:22px 18px}.witness{padding:12px 10px}.inside{padding-left:4px}.task{padding:17px 13px}.stats{gap:13px 20px}.table-scroll{max-width:100%}.formula-label code{margin:4px 0;display:block}th,td{padding:6px 7px}nav{margin:13px 5px}}
@media print{body{background:white}main{max-width:none;padding:0}.hero{background:white;color:var(--ink);border:1px solid var(--stroke)}.hero p,.hero .meta-line,.stats dt{color:var(--muted)}nav,.raw{display:none}.task{break-inside:auto}.witness,.reference{break-inside:avoid}}
"""


def render_report(report: dict) -> str:
    """Return a complete HTML document. All values from the report are escaped."""
    tasks = report["tasks"]
    evaluations = [_display_evaluation(item) for item in report["evaluations"]]
    task_list = list(tasks.items())
    mode = {"live": "Live engine run", "replay": "Archived engine run"}.get(report["mode"], report["mode"])
    candidates = sum(r["kind"] == "candidate" for r in evaluations)
    controls = sum(r["kind"] in {"correct", "equivalent", "mutant"} for r in evaluations)
    provenance_note = " Each candidate lists its source." if candidates else " This run contains calibration controls."
    recorded = report.get("recorded_utc")
    recorded_label = f' · recorded {_text(recorded)} UTC' if recorded else ""
    cells = sum(len(r.get("cells", [])) for r in evaluations)
    links = " ".join(f'<a href="#task-{i}">{_text(t["title"])}</a>' for i, (_, t) in enumerate(task_list))
    sections = "".join(
        _task(i, t, [r for r in evaluations if r["task"] == key])
        for i, (key, t) in enumerate(task_list)
    )
    stats = "".join(
        f"<div><dt>{label}</dt><dd>{size}</dd></div>"
        for label, size in (("Tasks", len(task_list)), ("Calibration controls", controls),
                            ("Candidates", candidates), ("Cells checked", cells))
    )
    details = _text(dict(report, evaluations=evaluations))
    source_note = ""
    if evaluations != report["evaluations"]:
        source_note = ('<p>This view uses short labels for the archived drafts. A replay writes the original identifiers '
                       'and source labels to <code>evaluation.json</code>.</p>')
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>DAX counterexamples on two ledgers</title>'
        f'<style>{_CSS}</style></head><body><main><header class="hero">'
        f'<span class="tag">{_text(mode)}</span><h1>DAX counterexamples on two ledgers</h1>'
        f'<p>Compare each measure with the expected result, then inspect the transactions that explain a mismatch.{provenance_note}</p>'
        f'<p class="meta-line">Prototype {_text(report["version"])} · '
        f'{_text(report["engine"])} {_text(report["engine_version"])}{recorded_label}</p>'
        f'<dl class="stats">{stats}</dl></header><nav aria-label="Report contents">{links}'
        '<a href="#full-report">Evaluation data</a></nav>'
        f'{sections}<details class="raw" id="full-report"><summary>Evaluation data (JSON)</summary>'
        f'{source_note}<pre><code>{details}</code></pre></details></main></body></html>'
    )

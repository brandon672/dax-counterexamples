"""Render a verified probe run as a self-contained ledger and deletion certificate."""
from html import escape
from pathlib import Path

from context_axioms import ADD, BOUNDS, COUNT, IDLE
from probe_schema import bindings


_TEMPLATE = Path(__file__).parent / "web_assets/probe_report.html"
_SIDE = {"left": "Left", "right": "Right", "a": "Part A", "b": "Part B", "union": "A ∪ B"}


def _h(text):
    return escape(str(text))


def _label(name):
    return _h(name.replace("_", " ").capitalize())


def _value(value):
    return "BLANK" if value is None else _h(value)


def _card(value):
    exact = _value(value)
    if value is None or len(exact) <= 9:
        return f"<strong>{exact}</strong>"
    return f'<strong class="compact" title="{exact}">≈{value:.6g}</strong>'


def _outputs(row):
    return " · ".join("Error" if c["error"] else _value(c["actual"]) for c in row["cells"]) or "No comparison"


def _table(headers, rows, *, ledger=False):
    heads = "".join(f'<th scope="col">{_h(h)}</th>' for h in headers)
    body = []
    for visible, values in rows:
        cells = "".join(f'<td data-label="{_h(k)}">{v}</td>'
                        for k, v in zip(headers, values, strict=True))
        body.append(f'<tr class="{"visible" if visible else ""}">{cells}</tr>')
    css = "ledger" if ledger else "list"
    return (f'<div class="scroll {css}" tabindex="0"><table><thead><tr>{heads}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def _detail(name, title, body):
    return f'<details id="{name}"><summary>{title}</summary>{body}</details>'


def _coverage(q):
    total, eligible = q["contexts"], q["eligible"]

    def ratio(n):
        if n is None or not total:
            return "unknown"
        return f"{n}/{total} ({n/total:.1%})"

    unresolved = q.get("unknown_contexts")
    note = f" Indeterminate matches: {unresolved}." if unresolved else ""
    return (f"Contexts with visible rows: {ratio(q['nonempty'])}. "
            f"Contexts with a matching row: {ratio(eligible)}.{note} "
            f"Distinct outputs: {q['distinct_outputs']}. "
            f"Filter selections: {q['selections']}. Grouping shapes: {q['states']}.")


_SAMPLING_NOTE = ("Counts include each appearance of a row under the outer filters of a search probe. "
                  "They exclude later attempts to shrink a witness. "
                  "Input matches do not establish which DAX branches ran.")


def quality_lines(q):
    """Compact text for both live probes and offline replays."""
    lines = [f"Evidence quality: {q['level']} ({q['generator']})", *q["reasons"], _coverage(q),
             f"Recognized conditions: {len(q['conditions'])}"]
    for c in q["conditions"]:
        lines.append(f"  {c['text']}  |  matched {c['yes']}, missed {c['no']}, unknown {c['unknown']}")
    for b in q["boundaries"]:
        lines.append(f"  {b['text']}  |  below {b['below']}, equal {b['equal']}, above {b['above']}")
    lines.extend(f"  Unresolved: {item}" for item in q["unsupported"])
    lines.append(_SAMPLING_NOTE)
    return lines


def _quality(q):
    conditions = q["conditions"]
    body = [f'<section id="quality"><h2>Evidence quality: {_h(q["level"])}</h2>']
    if q["reasons"]:
        body.append("<ul>" + "".join(f"<li>{_h(r)}</li>" for r in q["reasons"]) + "</ul>")
    body.append(f'<p>{_h(_coverage(q))}</p>')
    body.append(f'<p class="note">{_h(q["generator"])} · Recognized conditions: {len(conditions)}. '
                f'{_SAMPLING_NOTE}</p></section>')
    if conditions:
        rows = ((False, [_h(c[k]) for k in ("text", "yes", "no", "unknown")]) for c in conditions)
        details = _table(["Condition", "Matched", "Missed", "Unknown"], rows)
        if q["boundaries"]:
            bounds = ((False, [_h(b[k]) for k in ("text", "below", "equal", "above")]) for b in q["boundaries"])
            details += "<h3>Thresholds</h3>" + _table(["Boundary", "Below", "Equal", "Above"], bounds)
        body.append(_detail("conditions", "Row matches and boundaries", details))
    if q.get("groups"):
        groups = ((False, [_h(g["operator"]), _SIDE[g["side"]], _h(g["entities"]),
                           _h(g["dates"]), _h(g["observations"])]) for g in q["groups"])
        body.append(_detail("groups", "Filter and grouping states",
                            _table(["Operator", "View", "Entities", "Dates", "Observations"], groups)))
    if q["unsupported"]:
        why = "".join(f"<li>{_h(item)}</li>" for item in q["unsupported"])
        body.append(_detail("unsupported", f'Unsupported conditions · {len(q["unsupported"])}', f"<ul>{why}</ul>"))
    return "".join(body)


def _external_views(model, case, result):
    axes = model.get("axes", {"entity": ["E", "Entity"], "date": ["D", "Date"]})
    sides = ("a", "b", "union") if "union" in case else ("left", "right")
    for side, cell in zip(sides, result["cells"], strict=True):
        tables = case.get("right_tables", case["tables"]) if side == "right" else case["tables"]
        choice = case[side]
        grids = []
        for name, rows in tables.items():
            if name not in model["keys"]:
                continue
            columns = list(model["schema"][name])
            # Recorded row IDs reflect filter propagation through relationships,
            # which a direct comparison with the selected members can miss.
            ids = cell["visible_by_table"][name]
            visible = [r[model["keys"][name]] in ids for r in rows]
            grids.append(dict(name=name, columns=columns, visible=visible,
                              rows=[[r[c] for c in columns] for r in rows]))
        yield dict(side=side, **choice, **cell, grids=grids, axes=axes)


def _explain(case, result):
    name = case["axiom"]
    values = [c["actual"] for c in result["cells"]]
    if name == IDLE:
        return "Adding an idle member should leave the value unchanged, including BLANK."
    if name == COUNT:
        return "All counts must be nonnegative integers. The union must be at least the larger count and at most their sum."
    if name in (ADD, BOUNDS):
        if None in values:
            return "The contract requires a number for each part and their union. The measure returned BLANK."
        a, b, _ = values
        if name == ADD:
            return f"The two parts are disjoint. Their contributions should sum to {_value(a+b)} in the union."
        return f"The combined value should lie between {_value(min(a,b))} and {_value(max(a,b))}."
    from context_lab import _explain as explain
    return _h(explain(result, case))


def _view(view):
    side = view["side"]
    filters = ""
    for role, key in (("entity", "entities"), ("date", "dates")):
        label = key.capitalize()
        if "axes" in view:
            table, col = view["axes"][role]
            label = f"{table}[{col}]"
        filters += f'<dt>{_h(label)}</dt><dd>{", ".join(map(_h, view[key]))}</dd>'
    body = [f'<div id="view-{side}" class="context"><dl>{filters}</dl>']
    for grid in view["grids"]:
        rows, visible = grid["rows"], grid["visible"]
        body.append(f'<h3>{_h(grid["name"])} <small>{sum(visible)} of {len(rows)} visible</small></h3>')
        body.append(_table(grid["columns"], ((show, map(_value, row)) for show, row in zip(visible, rows, strict=True)),
                           ledger=True) if rows else "<p>No records remain in this table.</p>")
    return "".join(body) + "</div>"


_MATRIX_CSS = """
.matrix{table-layout:fixed;border:1px solid var(--line);margin-top:12px}
.matrix th:first-child{width:40%}
.matrix th[scope=row]{font-weight:500}
.matrix td{font:13px/1.5 ui-monospace,Consolas,monospace}
.matrix .reading td{font:650 clamp(15px,3vw,23px)/1.25 system-ui}
.matrix .delta td{font-weight:650;background:#fff2df;color:#714120}
.matrix .field th{color:var(--teal);background:var(--mint);font-family:ui-monospace,Consolas,monospace}
.matrix th,.matrix td{padding:8px;overflow-wrap:anywhere}
@media(max-width:480px){.matrix th,.matrix td{font-size:11px;padding:6px 4px}}
"""


def _shape_comparison(step):
    """Keep both observations on screen, including on a narrow report iframe."""
    if len(step["cells"]) != 2:
        return "<p>No comparable pair was recorded.</p>"
    left, right = step["cells"]
    cells = (left, right)

    def line(label, values, css=""):
        columns = "".join(f"<td>{_h(v)}</td>" for v in values)
        return f'<tr class="{css}"><th scope="row">{_h(label)}</th>{columns}</tr>'

    def joined(values):
        return ", ".join(map(str, values)) or "None"

    def reading(c):
        return "Error" if c["error"] else "BLANK" if c["actual"] is None else c["actual"]

    body = [line("Output", map(reading, cells), "reading")]
    for attr, caption in (("selection", "Selected"), ("members", "Effective")):
        for axis in ("entities", "dates"):
            body.append(line(f"{caption} {axis}", (joined(c[attr][axis]) for c in cells)))
    for table in left["visible_by_table"]:
        body.append(line(f"{table} · visible IDs", (joined(c["visible_by_table"][table]) for c in cells)))
    for i, (table, col) in enumerate(right["fields"]):
        body.append(f'<tr class="field"><th colspan="3">{_h(table)}[{_h(col)}]</th></tr>')
        for attr, caption in (("scope", "ISINSCOPE"), ("one", "HASONEVALUE"), ("rolled", "Rolled up")):
            flags = [c[attr][i] for c in cells]
            body.append(line(caption, ("True" if v else "False" for v in flags),
                             "delta" if flags[0] != flags[1] else ""))
    headers = "".join(f'<th scope="col">{_label(c["shape"])}</th>' for c in cells)
    levels = " → ".join(f'{_h(g["table"])}[{_h(g["column"])}] '
                        + ("(rolled up)" if g["rolled"] else f'= {_value(g["value"])}') for g in step["groups"])
    return (f'<p class="note">Matrix levels · {levels}</p>'
            f'<table class="matrix" aria-label="Native query comparison"><thead><tr><th scope="col">Observation</th>'
            f'{headers}</tr></thead><tbody>{"".join(body)}</tbody></table>')


def _shape_witness(plan, reduced):
    result, case = reduced["after"], reduced["case"]
    left, right = result["cells"]
    changed = [f'{_h(t)}[{_h(c)}]' for i, (t, c) in enumerate(right["fields"])
               if left["scope"][i] != right["scope"][i]]
    explanation = ("The visible facts and effective members agree. "
                   + ("Grouping changes ISINSCOPE for " + ", ".join(changed) + ". " if changed else
                      "The matrix rolls its grouping fields up to a total. ")
                   + "The selected rule requires both views to return the same value.")
    body = (f'<section><div class="flag">Matrix rule violation</div><h1>{_label(result["axiom"])}</h1>'
            f'<p class="finding">{explanation}</p>{_shape_comparison(result)}'
            '<p class="note">ISINSCOPE records a grouping level. HASONEVALUE tests how many distinct values '
            'remain visible. An outer filter can restrict a column to one value without grouping by it.</p>')
    spec = plan["schema"]
    visible = left["visible_by_table"]
    for table, key in spec["keys"].items():
        columns = list(spec["schema"][table])
        rows = [(r[key] in visible[table], [_value(r[c]) for c in columns]) for r in case["tables"][table]]
        body += f'<h3>{_h(table)} <small>Visible rows highlighted</small></h3>'
        body += _table(columns, rows, ledger=True) if rows else "<p>No records remain.</p>"
    return body + "</section>" + _certificate(reduced["trace"], matrix=True)


def _witness(plan, reduced):
    case, result, trace = reduced["case"], reduced["after"], reduced["trace"]
    if "groups" in case:
        return _shape_witness(plan, reduced)
    if plan.get("schema"):
        views = list(_external_views(plan["schema"], case, result))
    else:
        from context_lab import _ledgers
        from context_native import schema_contract
        views = list(_ledgers(schema_contract(plan["task"]), case, result))
    tabs = []
    for i, view in enumerate(views):
        side = view["side"]
        tabs.append(f'<input type="radio" id="pick-{side}" aria-controls="view-{side}" '
                    f'name="pick" {"checked" if i == 0 else ""}>'
                    f'<label data-side="{side}" for="pick-{side}">{_SIDE[side]}'
                    f'{_card(view["actual"])}</label>')
    layout = "triad" if len(views) == 3 else "pair"
    axis = f' · {_label(result["axis"])} axis' if "axis" in result else ""
    card = (f'<section><div class="flag">Law violation{axis}</div><h1>{_label(result["axiom"])}</h1>'
            f'<p class="finding">{_explain(case, result)}</p>'
            f'<fieldset class="{layout}"><legend>Compare filters</legend>'
            + "".join(tabs) + "".join(map(_view, views)) + "</fieldset>"
            '<p class="note">Highlighted rows pass the outer filters. The measure can change those filters.</p></section>')
    if any(len(_value(v["actual"])) > 9 for v in views):
        card += _detail("precision", "Full precision", _outputs(result))
    return card + _certificate(trace)


def _certificate(trace, *, matrix=False):
    checks = []
    if not trace["one_minimal"] or [v["removed"] for v in trace["certificate"]] != trace["minimal"]:
        raise ValueError("Incomplete 1-minimal certificate.")
    for test in trace["certificate"]:
        item = trace["evaluations"][test["evaluation"]]["verdict"]
        if test["matches"] or item["matches"]:
            raise ValueError("A deletion still preserves the violation.")
        outcome = _outputs(item["result"]) if "result" in item else _h(item.get("detail", "Precondition lost"))
        checks.append((False, [_h(test["removed"]), _label(item["reason"]), outcome]))
    items = "record, selected member or grouping level" if matrix else "record or selected member"
    body = (f'<p>No single {items} can be removed while preserving the same violation. '
            'Other deletion orders may yield smaller examples.</p>'
            + _table(["Removed", "Decision", "Outputs or precondition"], checks))
    return _detail("proof", f"1-minimal certificate · {len(checks)} checks", body)


def render(data, *, recorded=False):
    """Use native HTML controls so the Studio sandbox can disable scripts."""
    plan, steps, scope = data["plan"], data["steps"], data["scope"]
    name = "Custom schema" if plan.get("schema") else f'Task {_h(plan["task"])}'
    if recorded:
        name = "Recorded run · Support billing"
    errors = sum(r["state"] == "runtime_error" for r in steps)
    title = _h(plan.get("measure_name") or "Context Probe")
    sections = [f'<header><span>{title}</span><b>{name}</b></header>',
                f'<p class="note">{_label(plan["strategy"])} · Probe budget used {len(steps)}/{_h(plan["budget"])} '
                f'· Native requests {len(data["receipts"])}</p>']
    if data["reduction"]:
        sections.append(_witness(plan, data["reduction"]))
    elif errors or scope and scope["counts"]["errors"]:
        sections.append('<section><h1>Execution errors</h1><p>Some contexts failed to evaluate. '
                        'Inspect the error cells before interpreting the other results.</p></section>')
    else:
        sections.append('<section><h1>No violation observed</h1><p>Other inputs or untested rules '
                        'may still expose a contradiction.</p></section>')
    if data.get("quality"):
        sections.append(_quality(data["quality"]))
    pairs = [(i, r) for i, r in enumerate(steps, 1) if "groups" in r]
    if pairs:
        comparisons = []
        for i, r in pairs:
            title_ = f'Step {i} · {_label(r["axiom"])} · {_label(r["state"])}'
            comparisons.append(_detail(f"matrix-{i}", title_, _shape_comparison(r)))
        sections.append('<section id="matrix"><h2>Matrix comparisons</h2>'
                        '<p class="note">Each pair shows the original search inputs before reduction. '
                        'Inapplicable pairs do not count as successful checks.</p>'
                        + "".join(comparisons) + "</section>")
    if scope:
        counts = scope["counts"]
        text = (f'<section><h2>Bounded checks · {_label(scope["status"])}</h2>'
                f'<p>{counts["ledgers"]} representative ledgers · {counts["selections"]} selections · '
                f'{counts["laws"]} law checks · {counts["errors"]} error cells</p>')
        if scope["certificate"]:
            cert = scope["certificate"]
            limit = cert["scope"]["max_rows"]
            unit = "row" if limit == 1 else "rows"
            text += (f'<p>Verified up to {_h(limit)} {unit} in this finite domain. '
                     f'Tabular {_h(cert["version"])}.</p><code>{_h(cert["receipts_sha256"])}</code>')
        sections.append(text + "</section>")
    rules = plan.get("schema", {}).get("axioms", [])
    if any("@" in rule for rule in rules):
        scopes = [(False, [_label(law), "Both axes" if len(axes) == 2 else _label(axes[0]) + " only"])
                  for law, axes in bindings(rules).items()]
        sections.append(_detail("rules", "Declared rules", _table(["Law", "Scope"], scopes)))
    history = [(False, [str(i), _h(r["operator"]), _label(r["axiom"]), _outputs(r), _label(r["state"])])
               for i, r in enumerate(steps, 1)]
    if history:
        unit = "probe" if len(steps) == 1 else "probes"
        sections.append(_detail("history", f"Search history · {len(steps)} {unit}",
                                _table(["Step", "Operator", "Law", "Outputs", "Outcome"], history)))
    hints = [f'<h3>{_label(r["family"])} <small>{r["score"]}/3</small></h3><ul>'
             + "".join(f"<li>{_h(reason)}</li>" for reason in r["reasons"]) + "</ul>"
             for r in data["ranking"] if r["score"]]
    sections.append(_detail("signals", f"Static risk signals · {len(hints)}",
                            "".join(hints) or "<p>No matching structural signals.</p>"))
    sections.append(_detail("formula", "Inspect DAX", f'<pre>{_h(plan["expression"])}</pre>'))
    dependencies = plan.get("schema", {}).get("measures", [])
    if dependencies:
        bodies = "".join(f'<h3>{_h(m["table"])}[{_h(m["name"])}]</h3><pre>{_h(m["expression"])}</pre>'
                         for m in dependencies)
        sections.append(_detail("dependencies", f"Native model measures · {len(dependencies)}",
                                "<p>Evaluated on synthetic rows in their declared home tables.</p>" + bodies))
    template = _TEMPLATE.read_text(encoding="utf-8")
    if pairs or data["reduction"] and "groups" in data["reduction"]["case"]:
        template = template.replace("</style>", _MATRIX_CSS + "</style>", 1)
    return template.replace("__REPORT__", "\n".join(sections)).replace("__TITLE__", title, 1)

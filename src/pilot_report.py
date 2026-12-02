"""Offline paired-comparison report for the independent-ledger pilot."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

from lab_paths import ROOT
from bench_report import h, matrix
from ledger_model import loads, validate_lock
from ledger_report import KEYS, STATES, STYLE, TABLES, expectation, number, observation
from pilot_score import aggregate


TREATMENTS = {"original": "Original formula", "all_zero": "Always replace BLANK with zero", "guarded": "Apply the frozen rule"}
GROUPS = {"main": "Independent authors", "supplement": "Supplementary cases", "internal": "Internal controls"}
INTAKE_GROUPS = {**GROUPS, "duplicate": "Repeat submission", "excluded": "Excluded"}
CELL_STATES = {
    "eligible": STATES["eligible"], "duplicate": "Repeated filter", "duplicate_conflict": "Repeated filter with conflicting expectations",
    **{key: STATES[key] for key in (
        "reference_error", "reference_disagreement", "human_disagreement", "insufficient", "unanswered"
    )},
}
EXTRA_STYLE = """
.skip{position:absolute;left:-10000px}.skip:focus{position:static}
.eyebrow{color:var(--green);font-size:.85rem;font-weight:700;letter-spacing:.08em}
article{margin:18px 0 26px;min-width:0}h4{margin:1em 0 .4em}
.subline{font-size:.85rem;display:block;color:var(--muted);overflow-wrap:anywhere}
.fraction{white-space:nowrap}.empty{padding:.7em 1em;border-left:3px solid var(--line);background:white}
.state{font-weight:600}.exception{color:#873f24}.scope{overflow-wrap:anywhere}
a:focus-visible,summary:focus-visible,.table-scroll:focus-visible{outline:3px solid #126177;outline-offset:2px}
.table-scroll{scrollbar-color:#879e94 #e9efeb}.table-scroll td{overflow-wrap:anywhere}summary{min-height:40px}
section{scroll-margin-top:1rem}.reason{min-width:12em}.skip:focus{outline-offset:0}
@media print{details::details-content{display:contents}.skip{display:none}}
"""


def fraction(n, d, empty="Undefined"):
    if not d:
        return empty
    return f'<span class="fraction">{n} / {d}</span>'


def metric_table(stats, label):
    rows = []
    for arm, name in TREATMENTS.items():
        s = stats[arm]
        pairs = s["evaluable_pairs"]
        rows.append([
            h(name), fraction(s["pass"], s["eligible"]),
            str(s["error"]) if s["eligible"] else "Not evaluated",
            fraction(s["newly_pass"], s["original_fail"]),
            fraction(s["newly_fail"], s["original_pass"]),
            fraction(s["all_pass"], pairs, "Not evaluated"),
            str(s["gained_all"]) if pairs else "Not evaluated",
            str(s["lost_all"]) if pairs else "Not evaluated",
        ])
    return matrix(["Treatment", "Correct / eligible cells", "Execution errors", "Fixed / originally wrong", "Broken / originally correct",
                   "Complete passes / evaluable pairs", "Complete passes gained", "Complete passes lost"], rows, label)


def stratum(group, authors):
    name = GROUPS[group]
    members = [author for author in authors if author["group"] == group]
    ledgers = [ledger for author in members for ledger in author["ledgers"]]
    heading = f'<article id="group-{group}"><h3>{name}</h3>'
    if not ledgers:
        return heading + '<p class="empty">No reviewed ledgers in this group.</p></article>'
    cells = [cell for ledger in ledgers for cell in ledger["cells"]]
    flow = Counter(cell["state"] for cell in cells)
    samples = {sample for ledger in ledgers for sample in ledger["samples"]}
    people = len({author["participant"] for author in members})
    stats = aggregate(ledgers)
    counts = f'Authors {people}' if group == "main" else f'Sources {people}'
    return (heading + f'<p>{counts} · Ledgers {len(ledgers)} · Distinct drafts {len(samples)} · '
            f'Submitted filters {len(cells)} · Eligible draft–filter pairs {stats["original"]["eligible"]}</p>'
            + metric_table(stats, name + " by treatment")
            + '<details><summary>Filter counts</summary>'
            + matrix(["Final state", "Filters"], [[text, str(flow[key])] for key, text in CELL_STATES.items()],
                     name + " filter counts") + '</details></article>')


def scope_label(cell, task):
    parts = [cell["id"], cell["month"]]
    if task == "07":
        parts.append(cell["store"] or "All stores")
    return " · ".join(parts)


def state_text(cell):
    final = CELL_STATES[cell["state"]]
    detail = ""
    if cell["initial_state"] != cell["state"]:
        detail += '<span class="subline">Before deduplication · ' + h(CELL_STATES[cell["initial_state"]]) + '</span>'
    if cell.get("duplicate_of") is not None:
        detail += '<span class="subline">First matching filter · ' + h(cell["duplicate_of"]) + '</span>'
    color = "eligible" if cell["state"] == "eligible" else "exception"
    return f'<span class="state {color}">{h(final)}</span>' + detail


def reason(cell):
    return '<span class="reason">' + (h(cell["expect"]["reason"]) or "No reason supplied") + '</span>'


def read_followups(row, locks_dir):
    """Read only the audited post-freeze suffix, preserving scope IDs across revisions."""
    later = row.get("later_digests", [])
    if not later:
        return []
    directory = Path(locks_dir).resolve()
    pinned = row["digest"]
    filenames = [later[-1], pinned, row["root_digest"], *row.get("registered_later_digests", [])]
    for name in dict.fromkeys(filenames):
        file = (directory / f"{name}.json").resolve()
        if file.parent != directory or not file.is_file():
            continue
        envelope = loads(file.read_text(encoding="utf-8-sig"))
        validate_lock(envelope)
        history = envelope["history"]
        ids = [rev["digest"] for rev in history]
        if ids[0] != row["root_digest"] or history[0]["draft"]["task"] != row["task"] or pinned not in ids:
            continue
        start = ids.index(pinned) + 1
        if ids[start:] != later:
            continue
        notes = []
        for index in range(start, len(history)):
            before, after = history[index - 1]["draft"], history[index]["draft"]
            old = {scope["id"]: scope for scope in before["scopes"]}
            new = {scope["id"]: scope for scope in after["scopes"]}
            changes = [{"id": sid, "before": old.get(sid), "after": new.get(sid)}
                       for sid in dict.fromkeys([*old, *new]) if old.get(sid) != new.get(sid)]
            tables = {}
            for table, new_rows in after["tables"].items():
                key = KEYS[table]
                left = {r[key]: r for r in before["tables"][table]}
                right = {r[key]: r for r in new_rows}
                if left != right:
                    tables[table] = {
                        "added": sorted(right.keys() - left.keys()),
                        "removed": sorted(left.keys() - right.keys()),
                        "modified": sorted(k for k in left.keys() & right.keys() if left[k] != right[k]),
                    }
            notes.append({"revision": index + 1, "digest": ids[index], "scopes": changes, "tables": tables})
        return notes
    raise ValueError("The submitted snapshots do not match the registered revision digests.")


def later_scope_view(ledger, sid):
    task = ledger["task"]
    rows = []
    for revision in ledger.get("followups", []):
        for change in revision["scopes"]:
            if change["id"] != sid:
                continue
            pair = []
            for scope in (change["before"], change["after"]):
                if scope is None:
                    pair.append("Filter absent from this revision")
                else:
                    pair.append(h(scope_label(scope, task)) + "<br>" + expectation(scope["expect"], task)
                                + "<br>" + reason(scope))
            rows.append([f'Revision {h(revision["revision"])}<span class="subline">{h(revision["digest"])}</span>', *pair])
    if not rows:
        return ""
    return matrix(["Post-freeze revisions", "Previous filter, expectation and reason", "Revised filter, expectation and reason"], rows, "Changes to this filter")


def revision_view(ledger, anchor):
    revisions = ledger.get("followups", [])
    if not revisions:
        return ""
    rows = []
    for rev in revisions:
        tables = []
        for table, change in rev["tables"].items():
            actions = []
            for key, text in (("added", "Added"), ("removed", "Removed"), ("modified", "Changed")):
                if change[key]:
                    actions.append(text + " " + ", ".join(map(str, change[key])))
            tables.append(f'{TABLES[table]} ({KEYS[table]}) · ' + h(", ".join(actions)))
        rows.append([f'Revision {h(rev["revision"])}<span class="subline">{h(rev["digest"])}</span>',
                     h(", ".join(change["id"] for change in rev["scopes"])) or "None", "<br>".join(tables) or "None"])
    content = matrix(["Revision and digest", "Changed filter IDs", "Transaction edits and primary keys"], rows, "Post-freeze revision index")
    frozen = {c["id"] for c in ledger["cells"]}
    new = dict.fromkeys(c["id"] for rev in revisions for c in rev["scopes"] if c["id"] not in frozen)
    for sid in new:
        content += f'<p>Filter added after freeze · {h(sid)}</p>' + later_scope_view(ledger, sid)
    return (f'<details id="{anchor}"><summary>Later revisions · {len(revisions)}</summary>'
            '<p>Scoring uses the frozen ledger. The changes below follow revision order.</p>' + content + '</details>')


def transaction_view(ledger, cell):
    task, tables = ledger["task"], ledger["tables"]
    keys = cell["rows"]
    totals = {}
    sections = []
    for table, ids in keys.items():
        pk = KEYS[table]
        wanted = set(ids)
        records = [r for r in tables[table] if r[pk] in wanted]
        totals[table] = records
        label = f'{TABLES[table]} · {table} ({pk})'
        sections.append(f'<p>{h(label)} · ' + (h(", ".join(map(str, ids))) if ids else "None") + '</p>')
        if records:
            columns = list(records[0])
            sections.append(matrix(columns, [[h(r[c]) for c in columns] for r in records], label))
    if task == "05":
        payments = totals["P"]
        calc = (f'Selected orders ({len(totals["Orders"])}) have {len(payments)} matching receipts. '
                f'These receipts total {sum(row["Amount"] for row in payments)}.')
    else:
        sales = totals["Sales"]
        revenue = sum(row["Revenue"] for row in sales)
        cost = sum(row["Cost"] for row in sales)
        calc = (f'Selected sales lines ({len(sales)}) give revenue {revenue}, cost {cost}, '
                f'gross profit {revenue - cost}. '
                + ("Zero revenue leaves the margin undefined." if not revenue else "Divide gross profit by revenue to obtain the margin."))
    return '<p>' + h(calc) + '</p><details><summary>Inspect transactions and primary keys</summary>' + "".join(sections) + '</details>'


def cell_view(ledger, cell, anchor):
    task = ledger["task"]
    rows = []
    for sample, arms in cell["candidates"].items():
        for arm, item in arms.items():
            rows.append([h(sample), h(TREATMENTS[arm]), observation(item, task), h(STATES[item["score"]])])
    later = later_scope_view(ledger, cell["id"])
    return (f'<details id="{anchor}"><summary>{h(scope_label(cell, task))} · {state_text(cell)}</summary>'
            + matrix(["Author expectation", "Original reason", "Python reference", "Native reference DAX"],
                     [[expectation(cell["expect"], task), reason(cell), number(cell["python"], task),
                       observation(cell["gold"], task)]], "Expectation and reference results")
            + (f'<div id="{anchor}-later">{later}</div>' if later else "")
            + transaction_view(ledger, cell)
            + matrix(["Draft ID", "Treatment", "Engine result", "Score"], rows, "Results by formula") + '</details>')


def disputes(authors):
    rows = []
    for i, author in enumerate(authors):
        for j, ledger in enumerate(author["ledgers"]):
            task = ledger["task"]
            for k, cell in enumerate(ledger["cells"]):
                if cell["state"] == "eligible":
                    continue
                followup = any(change["id"] == cell["id"] for rev in ledger.get("followups", [])
                               for change in rev["scopes"])
                rows.append([h(author["participant"]) + '<span class="subline">' + GROUPS[author["group"]] + '</span>',
                             h(task), f'<a href="#cell-{i}-{j}-{k}">{h(scope_label(cell, task))}</a>',
                             state_text(cell), expectation(cell["expect"], task), reason(cell),
                             number(cell["python"], task), observation(cell["gold"], task),
                             f'<a href="#cell-{i}-{j}-{k}-later">Compare the recorded revisions</a>' if followup else "No later revision"])
    if not rows:
        return '<p class="empty">There are no unscored filters.</p>'
    return matrix(["Author or source", "Task", "Filter", "Reason for exclusion", "Original expectation", "Original explanation",
                   "Python reference", "Native reference DAX", "Follow-up"], rows, "Disputed and unscored filters")


def author_detail(author, i):
    parts = [f'<article><h3>{h(author["participant"])} · {GROUPS[author["group"]]}</h3>']
    for j, ledger in enumerate(author["ledgers"]):
        title = f'Task {ledger["task"]} · {ledger["title"]}'
        parts.append(f'<h4>{h(title)}</h4><p class="meta digest">Locked revision SHA-256 · {h(ledger["digest"])}</p>')
        for sample in ledger["samples"]:
            parts.append(f'<p class="scope"><strong>{h(sample)}</strong></p>')
            parts.append(metric_table(aggregate([ledger], sample), title + " " + sample))
        parts.append('<details><summary>Inspect expression IDs for each treatment</summary>')
        parts.append(matrix(["Draft", "Treatment", "Frozen expression ID"],
                            [[h(sample), h(TREATMENTS[arm]), h(ident)] for sample, arms in ledger["formulas"].items()
                             for arm, ident in arms.items()], "Frozen expression ID"))
        parts.append('</details>')
        parts.append(revision_view(ledger, f"revisions-{i}-{j}"))
        parts.extend(cell_view(ledger, cell, f"cell-{i}-{j}-{k}") for k, cell in enumerate(ledger["cells"]))
    parts.append('<p class="meta digest">Native engine · ' + h(author["engine"]) + ' ' + h(author.get("engine_version", ""))
                 + ' · Native request SHA-256 · ' + h(author.get("input_sha256", "Unavailable")) + '</p></article>')
    return "".join(parts)


def intake_view(rows, calibration):
    if not rows:
        if calibration:
            return '<p>Calibration uses the two project-generated example ledgers.</p>'
        return '<p class="empty">Intake contains 0 submissions. No external outcomes have been observed.</p>'
    return matrix(["Author or source ID", "Task", "Intake group", "Recorded reason"],
                  [[h(row["participant"]), h(row["task"]), h(INTAKE_GROUPS[row["group"]]),
                    h(row["reason"])] for row in rows], "Intake")


def calibration_display(authors):
    """Translate the two public fixtures for display, after native scoring."""
    catalog = ROOT / "examples" / "ledgers" / "display.en.json"
    translations = json.loads(catalog.read_text(encoding="utf-8"))
    authors = deepcopy(authors)
    for author in authors:
        author["participant"] = "Project calibration fixtures"
        for ledger in author["ledgers"]:
            labels = translations[ledger["digest"]]
            ledger["title"] = labels.get(ledger["title"], ledger["title"])
            for cell in ledger["cells"]:
                for key in ("id", "store", "duplicate_of"):
                    cell[key] = labels.get(cell[key], cell[key])
                reason = cell["expect"]["reason"]
                cell["expect"]["reason"] = labels.get(reason, reason)
            for row in ledger["tables"].get("Sales", []):
                row["Store"] = labels.get(row["Store"], row["Store"])
    return authors


def render(data):
    """Return a self-contained, keyboard-readable HTML report from verified pilot output."""
    calibration = data["mode"] == "calibration"
    title = "Internal calibration report" if calibration else "Independent ledger pilot"
    authors = calibration_display(data["authors"]) if calibration else data["authors"]
    intro = ("Two project-generated ledgers test the scoring pipeline. Names and notes in these fixtures are translated from Chinese. The locked files retain the original entries."
             if calibration else "This local report compares each received ledger with the Python and native DAX references. Author entries retain their recorded language.")
    parts = [f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
             '<meta name="viewport" content="width=device-width, initial-scale=1">'
             f'<title>{title} · DAX Counterexample Lab</title><style>{STYLE}{EXTRA_STYLE}</style>'
             '</head><body><a class="skip" href="#summary">Skip to results</a><main>'
             '<header><p class="eyebrow">DAX Counterexample Lab · Independent ledger pilot</p>'
             f'<h1>{title}</h1><p class="lead">{intro}</p></header>'
             '<nav aria-label="Report sections"><a href="#summary">Results by group</a><a href="#intake">Intake</a>'
             '<a href="#exceptions">Disputed and unscored filters</a><a href="#evidence">Evidence by author and task</a></nav>'
             '<section id="summary"><h2>Results by group</h2>'
             '<p>One observation pairs a draft with an eligible filter. The fix rate uses originally wrong cells as its denominator. The break rate uses originally correct cells. '
             'A complete pass requires every eligible filter for an author, task and draft to pass. Execution errors count as failures.</p>']
    order = ("internal", "main", "supplement") if calibration else tuple(GROUPS)
    parts.extend(stratum(group, authors) for group in order)
    parts.extend(['</section><section id="intake"><h2>Intake</h2>', intake_view(data["intake"]["rows"], calibration),
                  '</section><section id="exceptions"><h2>Disputed and unscored filters</h2>', disputes(authors),
                  '</section><section id="evidence"><h2>Evidence by author and task</h2>'])
    if authors:
        parts.extend(author_detail(author, i) for i, author in enumerate(authors))
    else:
        parts.append('<p class="empty">No ledgers have been reviewed.</p>')
    parts.append('</section></main></body></html>')
    return "".join(parts)

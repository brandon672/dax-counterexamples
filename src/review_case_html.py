"""Rebuild the standalone task 01 case from the archived v1.0.0 observations."""

import argparse
from html import escape
from pathlib import Path
from string import Template

from lab_paths import ROOT
from audit_empty_store import alternate_state, context_inventory
from experiment import replay


DEST = ROOT / "docs" / "reviews" / "empty-store.html"
MODEL_DRAFT = "initial-qwen-coder-7b-01"


def render():
    tasks, _, _, _, reports, _, _ = replay()
    task = next(t for t in tasks if t["id"] == "01")
    ledger = next(c for c in task["cases"] if c["id"] == "01-base")
    draft = next(r for r in reports if r["id"] == MODEL_DRAFT)
    checks = {c["scope"]: c for c in draft["checks"] if c["case"] == ledger["id"]}
    rows = ledger["tables"]["Sales"]
    inventory = context_inventory(task)
    result_rows = []
    labels = {"pass": "Pass", "mismatch": "Mismatch", "error": "Execution error"}
    for scope in ledger["scopes"]:
        check = checks[scope["id"]]
        store = scope["filters"][0]["values"][0] if scope["filters"] else None
        heading = "Grand total" if store is None else "Store " + str(store)
        strict = check["state"]
        transactions = inventory[ledger["id"], scope["id"]]["transactions"]
        flexible = alternate_state(task["id"], check, transactions)
        value = "BLANK" if check["actual"] is None else str(check["actual"])
        result_rows.append(
            f'<tr data-strict="{strict}" data-flexible="{flexible}"><th scope="row">{escape(heading)}</th>'
            f'<td><strong class="actual">{escape(value)}</strong><small>Expected {check["expected"]}</small></td>'
            f'<td><span data-verdict="{strict}">{labels[strict]}</span></td></tr>'
        )
    ledger_rows = [
        "<tr>" + "".join(f"<td>{escape(str(row[k]))}</td>" for k in ("OrderID", "Store", "CustomerID")) + "</tr>"
        for row in rows
    ]
    return PAGE.substitute(
        result_rows="\n".join(result_rows), ledger_rows="\n".join(ledger_rows),
        expression=escape(draft["expression"]), n=len(checks), passed=sum(c["state"] == "pass" for c in checks.values())
    )


PAGE = Template("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Can Store C report zero customers? · DAX Counterexample Lab</title>
<style>
:root { color-scheme:light; --paper:#f7f9f3; --white:#fff; --ink:#193b36; --muted:#526964; --line:#d2dfd5; --teal:#175b50; }
* {box-sizing:border-box}
body {margin:0;background:var(--paper);color:var(--ink);font:16px/1.65 Inter,"Segoe UI",sans-serif}
.bar {border-bottom:1px solid var(--line);background:var(--white)}
.bar div,main {max-width:1000px;margin:auto;padding:0 clamp(18px,4vw,48px)}
.bar div {min-height:56px;display:flex;align-items:center;gap:12px;color:var(--muted);font-size:14px}
.bar b {font-size:17px;color:var(--teal)}
header {padding:clamp(24px,5vw,54px) 0 26px;max-width:740px}
h1 {font-size:clamp(32px,5vw,52px);letter-spacing:-.055em;margin:0 0 10px;line-height:1.22}
h2,legend {font-size:20px;line-height:1.4;font-weight:700;margin:0 0 15px}
p {margin:0;color:var(--muted)}
.panels {display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:18px;align-items:start}
.panel {border:1px solid var(--line);border-radius:12px;background:var(--white);padding:clamp(15px,3vw,26px)}
fieldset {border:0;margin:0;padding:0;min-width:0}
fieldset legend {padding:0}
.choices {display:flex;flex-wrap:wrap;gap:6px}
.choices label {display:inline-flex;align-items:center;padding:6px 11px;gap:7px;color:var(--muted);background:#f2f5ef;border:1px solid var(--line);border-radius:5px;cursor:pointer;font-size:14px}
.choices label:has(input:checked) {background:#e2efe5;color:var(--teal);border-color:#4e806e}
input {margin:0;accent-color:var(--teal)}
label:focus-within {outline:3px solid #549183;outline-offset:2px}
.rule {min-height:3.6em;font-size:14px;margin:10px 0}
table {width:100%;border-collapse:collapse;text-align:left;font-size:14px}
caption {text-align:left;color:var(--muted);margin-bottom:5px}
th,td {padding:8px 7px;border-bottom:1px solid var(--line)}
th:first-child,td:first-child {padding-left:0}
thead {color:var(--muted);font-size:12px}
tbody th {font-weight:600}
.actual {font:600 16px/1.25 "Cascadia Mono",Consolas,monospace}
small {display:block;color:var(--muted);font-size:11px}
[data-verdict] {font-size:13px;color:#25614f;font-weight:600}
[data-verdict=mismatch],[data-verdict=error] {color:#9d461b}
.summary {margin-top:14px;font-size:14px;color:var(--ink)}
.formula {display:block;background:#eaf2e9;border-radius:5px;color:#204a40;padding:9px 10px;overflow-wrap:anywhere;font:13px/1.6 "Cascadia Mono",Consolas,monospace}
.ledger {margin:16px 0}
.note {font-size:14px}
.daily {margin-top:18px}
.daily h2 {margin-bottom:5px}
.daily-controls {display:grid;grid-template-columns:1fr 1fr minmax(112px,.7fr);gap:15px;align-items:end;margin:15px 0 4px}
.daily-controls label {display:grid;gap:5px;color:var(--muted);font-size:13px;font-weight:600}
select {width:100%;font:inherit;color:var(--ink);padding:8px;border-radius:5px;border:1px solid #a7bdb0;background:var(--white)}
.reading {min-height:65px;background:#edf3eb;border-radius:6px;padding:6px 12px}
.reading strong {display:block;font-size:20px}
.reading strong:empty {height:1.65em}
footer {padding:20px 0 32px;color:var(--muted);font-size:12px;overflow-wrap:anywhere}
@media(max-width:720px){.panels{grid-template-columns:1fr}.rule{min-height:0}header{padding-bottom:20px}}
@media(max-width:600px){.daily-controls{grid-template-columns:1fr}.reading{min-height:60px}}
@media print {body,.bar,.panel{background:#fff}.panels{display:block}.panel{break-inside:avoid;margin-bottom:12px}}
</style></head><body>
<div class="bar"><div><b>DAX Counterexample Lab</b><span aria-hidden="true">/</span><span>Task 01 · Customer counts</span></div></div>
<main><header><h1>Can Store C report zero customers?</h1>
<p>Customer X bought from stores A and B. Store C has no rows in the ledger. Qwen returned BLANK for C. Would you accept that value on a report of distinct customers?</p></header>
<div class="panels"><section class="panel" aria-label="Scoring rule and results">
<fieldset><legend>How should an empty store be scored?</legend><div class="choices">
<label><input type="radio" name="rule" value="strict" checked>Require zero</label>
<label><input type="radio" name="rule" value="flexible">Accept zero or BLANK</label>
</div></fieldset>
<p id="explanation" class="rule">The frozen reference expects 0 for an empty store. A BLANK counts as a mismatch.</p>
<noscript><p>The table shows the frozen rule. Enable JavaScript to change the rule or explore the daily report.</p></noscript>
<table id="results" aria-label="Distinct customer counts for four filter contexts"><thead><tr><th scope="col">Filter context</th><th scope="col">Engine result</th><th scope="col">Verdict</th></tr></thead>
<tbody>$result_rows</tbody></table>
<p class="summary" id="summary" aria-live="polite">$passed of $n baseline cells passed.</p>
</section>
<section class="panel" aria-labelledby="ledger-head"><h2 id="ledger-head">The measure and its transactions</h2>
<code class="formula">$expression</code>
<table class="ledger" aria-label="Transactions in the baseline ledger"><thead><tr><th scope="col">Order</th><th scope="col">Store</th><th scope="col">Customer</th></tr></thead><tbody>$ledger_rows</tbody></table>
<p class="note">X counts once in the grand total. The ledger records the order, store and customer. It has no date, opening status or confirmation that all transactions arrived.</p>
</section></div>
<section class="panel daily" aria-labelledby="daily-head"><h2 id="daily-head">Store C’s daily report</h2>
<p class="note">Suppose C was open today and no transactions have arrived. The daily report checks <code>StoreClose[IsComplete]</code> before counting buyers. Change the submission status to see when the report can display zero.</p>
<div class="daily-controls"><label for="completeness">Submission status
<select id="completeness"><option value="pending">Still unconfirmed</option><option value="confirmed">Confirmed complete</option></select></label>
<label for="display">Display after confirming no sales
<select id="display"><option value="zero">Show 0</option><option value="blank">Leave blank</option></select></label>
<div class="reading"><small>Store C · Distinct customers</small><strong id="dailyValue">Pending confirmation</strong></div></div>
<p id="dailyStatus" class="note" role="status">Ask the store whether it has finished reporting today’s transactions.</p>
</section>
<footer>Archived Qwen2.5-Coder-7B-Instruct first draft · v1.0.0 · 01-base. <a href="https://github.com/brandon672/dax-counterexamples/blob/main/docs/reviews/01-empty-store.md">Daily close example and scoring audit</a>.</footer></main>
<script>
const rows = [...document.querySelectorAll('#results tbody tr')];
const text = {pass:'Pass', mismatch:'Mismatch', error:'Execution error'};
const definition = {
  strict:'The frozen reference expects 0 for an empty store. A BLANK counts as a mismatch.',
  flexible:'The alternative rule accepts 0 or BLANK when the filter selects no transactions. Where sales exist, the distinct count must still match.'
};
function showRule(rule) {
  let passed = 0;
  for (const row of rows) {
    const state = row.dataset[rule];
    const badge = row.querySelector('[data-verdict]');
    badge.textContent = text[state];
    badge.dataset.verdict = state;
    if (state === 'pass') passed += 1;
  }
  document.getElementById('explanation').textContent = definition[rule];
  document.getElementById('summary').textContent = passed + ' of ' + rows.length + ' baseline cells passed.';
}
for (const radio of document.querySelectorAll('input[name="rule"]')) {
  radio.addEventListener('change', () => showRule(radio.value));
}
showRule(document.querySelector('input[name="rule"]:checked').value);
const complete = document.getElementById('completeness');
const display = document.getElementById('display');
function showDaily() {
  const confirmed = complete.value === 'confirmed';
  const empty = display.value === 'blank';
  document.getElementById('dailyValue').textContent = confirmed ? (empty ? '' : '0') : 'Pending confirmation';
  document.getElementById('dailyStatus').textContent = confirmed
    ? (empty ? 'Store C confirmed no sales today. This report leaves the cell blank.' : 'Store C confirmed no sales today. This report records zero customers.')
    : 'Ask the store whether it has finished reporting today’s transactions.';
}
for (const setting of [complete, display]) setting.addEventListener('change', showDaily);
showDaily();
</script></body></html>
""")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEST, help="Path for the generated self-contained HTML")
    args = parser.parse_args()
    page = render()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(page, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

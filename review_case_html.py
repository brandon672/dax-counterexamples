"""Rebuild the standalone task 01 case from the archived v1.0.0 observations."""

import argparse
from html import escape
from pathlib import Path
from string import Template

from audit_empty_store import alternate_state, context_inventory
from experiment import replay


ROOT = Path(__file__).resolve().parent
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
    labels = {"pass": "通过", "mismatch": "有差异", "error": "执行错误"}
    for scope in ledger["scopes"]:
        check = checks[scope["id"]]
        store = scope["filters"][0]["values"][0] if scope["filters"] else None
        heading = "公司合计" if store is None else "门店 " + str(store)
        strict = check["state"]
        transactions = inventory[ledger["id"], scope["id"]]["transactions"]
        flexible = alternate_state(task["id"], check, transactions)
        value = "BLANK" if check["actual"] is None else str(check["actual"])
        result_rows.append(
            f'<tr data-strict="{strict}" data-flexible="{flexible}"><th scope="row">{escape(heading)}</th>'
            f'<td><strong class="actual">{escape(value)}</strong><small>参考 {check["expected"]} 人</small></td>'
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
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>空门店应该显示几人？ · DAX 反例实验室</title>
<style>
:root { color-scheme:light; --paper:#f7f9f3; --white:#fff; --ink:#193b36; --muted:#526964; --line:#d2dfd5; --teal:#175b50; }
* {box-sizing:border-box}
body {margin:0;background:var(--paper);color:var(--ink);font:16px/1.65 Inter,"Segoe UI","Microsoft YaHei","PingFang SC",sans-serif}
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
<div class="bar"><div><b>DAX 反例实验室</b><span aria-hidden="true">/</span><span>题 01 · 业务口径复核</span></div></div>
<main><header><h1>空门店应该显示几人？</h1>
<p>同一位客户在 A、B 两店都买过东西。C 店在账本中没有交易。查看模型如何计算各店的购买客户数，再比较两种评分口径。</p></header>
<div class="panels"><section class="panel" aria-label="规则与计算结果">
<fieldset><legend>选择空门店的评分规则</legend><div class="choices">
<label><input type="radio" name="rule" value="strict" checked>严格计零</label>
<label><input type="radio" name="rule" value="flexible">允许留空</label>
</div></fieldset>
<p id="explanation" class="rule">原研究要求空门店返回数值 0。返回 BLANK 的格会记为有差异。</p>
<noscript><p>本页当前显示严格计零的结果。启用 JavaScript 后可切换评分规则。</p></noscript>
<table id="results" aria-label="四个筛选范围的购买客户数"><thead><tr><th scope="col">筛选范围</th><th scope="col">引擎返回</th><th scope="col">判定</th></tr></thead>
<tbody>$result_rows</tbody></table>
<p class="summary" id="summary" aria-live="polite">基准账本通过 $passed / $n 格。</p>
</section>
<section class="panel" aria-labelledby="ledger-head"><h2 id="ledger-head">回查交易与公式</h2>
<code class="formula">$expression</code>
<table class="ledger" aria-label="基准账本原始交易"><thead><tr><th scope="col">订单</th><th scope="col">门店</th><th scope="col">客户</th></tr></thead><tbody>$ledger_rows</tbody></table>
<p class="note">客户 X 同时出现在 A 和 B，公司合计时只算一人。账本仅记录订单、门店和客户，缺少日期、营业状态和数据上传状态。</p>
</section></div>
<section class="panel daily" aria-labelledby="daily-head"><h2 id="daily-head">店长日报（模拟）</h2>
<p class="note">假设 C 店今天已营业，系统还没看到交易。营业状态和上报完整性都是本次模拟给出的条件。这里单独设置日报显示方式，上方的引擎记录和评分保持原值。</p>
<div class="daily-controls"><label for="completeness">今天是否已确认上报完整
<select id="completeness"><option value="pending">待确认</option><option value="confirmed">已确认上报完整</option></select></label>
<label for="display">确认零交易后的显示
<select id="display"><option value="zero">显示 0 人</option><option value="blank">留空</option></select></label>
<div class="reading"><small>C 店 · 购买客户数</small><strong id="dailyValue">待核实</strong></div></div>
<p id="dailyStatus" class="note" role="status">尚未确认数据到齐，需要核对上报情况。</p>
</section>
<footer>原始记录来自 v1.0.0 · 01-base · Qwen2.5-Coder-7B-Instruct 初稿</footer></main>
<script>
const rows = [...document.querySelectorAll('#results tbody tr')];
const text = {pass:'通过', mismatch:'有差异', error:'执行错误'};
const definition = {
  strict:'原研究要求空门店返回数值 0。返回 BLANK 的格会记为有差异。',
  flexible:'事后比较允许无交易的筛选返回 0 或 BLANK。有交易时仍按去重人数判分。'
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
  document.getElementById('summary').textContent = '基准账本通过 ' + passed + ' / ' + rows.length + ' 格。';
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
  document.getElementById('dailyValue').textContent = confirmed ? (empty ? '' : '0 人') : '待核实';
  document.getElementById('dailyStatus').textContent = confirmed
    ? (empty ? '已确认当天没有交易。本张日报将该格留空。' : '已确认当天没有交易。本张日报显示 0 人。')
    : '尚未确认数据到齐，需要核对上报情况。';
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

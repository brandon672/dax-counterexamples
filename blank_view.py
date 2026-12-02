"""Render an offline cell-level reader from the frozen v1.3 engine observations."""
from calendar import monthrange
from datetime import date, timedelta
from itertools import groupby
import json

from bench_data import reference
from benchdata.catalog import english_specs
from blank_challenge import challenge_cases
from daxlab import input_hash
from experiment import equal


STRATEGIES = ("original", "all_zero", "guarded")
LEDGER_NOTES = {
    "01": ("One customer buys twice at East. West has no rows.",
           "One customer visits both stores, and each store also has a customer of its own."),
    "02": ("May has an anonymous paid order and a cancelled named order. June has a qualifying buyer.",
           "A customer buys twice in one month and pays again the next month. Anonymous and cancelled orders also appear."),
    "03": ("The buyers active in May and June first bought in April.",
           "A returning buyer switches stores. Two customers each visit both stores on their first day."),
    "04": ("Two orders placed in May and June are both paid in July.",
           "Receipts fall within the order month, in another month and across a quarter boundary."),
    "05": ("May orders have no receipts. A June payment belongs to an April order.",
           "One May order is unpaid. Another receives two payments, in June and July."),
    "06": ("Every receipt falls after the last selected day.",
           "Receipts span April, a gap between selected dates, the cutoff day and the following day."),
    "07": ("May has costs and zero revenue. June has no sales rows.",
           "East breaks even in May. In June, West's loss offsets the other store's profit."),
    "08": ("Sales and returns cancel out revenue but leave a residual cost.",
           "Net gross profit is zero in May. June has only returns, and July has another sale."),
    "09": ("May has zero revenue. June has sales but no defined margin for the preceding month.",
           "East in May and West in June each match their previous month's margin. The stores' share of company sales changes."),
    "10": ("The ledger contains requested and approved refunds. None are complete.",
           "One order has three completed refunds. Other rows include a cancellation and a July refund."),
    "11": ("A refund arrives in May, but all orders belong to the April cohort.",
           "One order has several completed refunds. Other orders have approved, zero-value or absent refunds."),
    "12": ("Month-end orders have yet to complete their observation window, including orders already refunded.",
           "Orders mature on different dates. Refunds include day 30, day 31 and a zero amount."),
}

RULE_REASONS = {
    "policy_unspecified": "The task leaves the empty-result display unspecified.",
    "preserve_blank": "The task explicitly requires BLANK for some selections.",
    "execution_error": "A development check failed during extraction or execution.",
    "mixed_failure": "At least one other numerical discrepancy remains.",
    "no_blank_mismatch": "No development cell returned BLANK where zero was required.",
    "no_nonzero_control": "No nonzero development cell returned the correct result.",
    "eligible": "Every development mismatch returned BLANK where zero was required. At least one nonzero control passed.",
}


def date_label(values):
    days = sorted(date.fromisoformat(day) for day in values)
    labels = []
    for _, consecutive in groupby(enumerate(days), key=lambda pair: pair[1].toordinal() - pair[0]):
        chunk = [day for _, day in consecutive]
        first, last = chunk[0], chunk[-1]
        if first.month == last.month and first.day == 1 and last.day == monthrange(last.year, last.month)[1]:
            labels.append(first.strftime("%Y-%m"))
        elif first == last:
            labels.append(first.isoformat())
        else:
            labels.append(f"{first.isoformat()} to {last.isoformat()}")
    return ", ".join(labels)


def describe_scope(scope):
    parts = []
    for f in scope["filters"]:
        if f["table"] == "D":
            parts.append(date_label(f["values"]))
        elif f["table"] == "Cutoff":
            parts.append("As of " + date_label(f["values"]))
        else:
            parts.append(", ".join(f["values"]))
    return " · ".join(parts) or "All stores"


def explain(key, case, scope, contract):
    tables = case["tables"]
    filters = {(f["table"], f["column"]): set(f["values"]) for f in scope["filters"]}
    days = filters.get(("D", "Date"), set())
    if key == "05":
        orders = {r["OrderID"] for r in tables["Orders"] if r["OrderDate"] in days}
        payments = [r["Amount"] for r in tables["P"] if r["OrderID"] in orders]
        return (f"Orders selected by order date ({len(orders)}) have {len(payments)} matching receipts "
                f"across the full ledger, for a total of {sum(payments)}.")
    if key == "07":
        stores = filters.get(("Sales", "Store"))
        rows = [r for r in tables["Sales"] if r["SaleDate"] in days and (stores is None or r["Store"] in stores)]
        revenue = sum(r["Revenue"] for r in rows)
        cost = sum(r["Cost"] for r in rows)
        if not rows:
            return "There are no sales rows for this filter. The margin is BLANK."
        if not revenue:
            return f"The selected rows have total cost {cost} and zero revenue. The margin is undefined."
        return f"Revenue is {revenue} and cost is {cost}. Divide gross profit of {revenue-cost} by revenue of {revenue}."
    return contract


def compact_table(name, rows):
    if name == "D":
        days = [r["Date"] for r in rows]
        first = date.fromisoformat(days[0])
        if days != [(first + timedelta(days=i)).isoformat() for i in range(len(days))]:
            raise ValueError("Expected a complete ordered daily calendar")
        return {"start": days[0], "length": len(days)}
    columns = list(rows[0])
    return {"columns": columns, "rows": [[r[c] for c in columns] for r in rows]}


def view_data(data):
    cases = challenge_cases()
    if input_hash(cases) != data["challenge"]:
        raise ValueError("Challenge ledgers do not match the archived results")
    tasks = {}
    cells = {}
    for t in english_specs():
        key = t["id"]
        ledgers = []
        for case, note in zip(cases[key], LEDGER_NOTES[key], strict=True):
            scopes = []
            for s in case["scopes"]:
                expected = reference(key, case, s)
                scopes.append({"id": s["id"], "label": describe_scope(s), "expected": expected,
                               "why": explain(key, case, s, t["prompt"])})
            ledgers.append({"id": case["id"], "note": case["change"], "note_en": note, "scopes": scopes,
                            "tables": {n: compact_table(n, v) for n, v in case["tables"].items()}})
        tasks[key] = {"title": t["title"], "prompt": t["prompt"].split("\n", 1)[-1], "cases": ledgers}
        cells[key] = [(c["id"], s["id"], s["expected"]) for c in ledgers for s in c["scopes"]]

    samples = []
    vectors = []
    vector_index = {}
    for row in data["rows"]:
        key = row["task"]
        results = []
        for strategy in STRATEGIES:
            fid = row[strategy]
            if fid not in vector_index:
                checks = data["observations"][fid]
                observed = {(c["case"], c["scope"]): c for c in checks}
                grid = cells[key]
                if len(observed) != len(checks) or set(observed) != {(c, s) for c, s, _ in grid}:
                    raise ValueError("Incomplete observation grid")
                vector = []
                for cid, sid, expected in grid:
                    c = observed[cid, sid]
                    if not equal(expected, c["expected"]):
                        raise ValueError("Challenge reference and archived expectation disagree")
                    vector.append([c["state"], c["actual"]])
                vector_index[fid] = len(vectors)
                vectors.append(vector)
            results.append(vector_index[fid])
        decision = row["decision"]
        samples.append({"id": row["sample"], "task": key, "group": row["group"], "model": row["model"],
                        "rule": decision["status"], "reason": decision["reason"],
                        "reason_en": RULE_REASONS[decision["reason_code"]],
                        "evidence": decision["evidence_count"], "controls": decision["nonzero_controls"],
                        "results": results})
    return {"tasks": tasks, "samples": samples, "vectors": vectors, "engine": data["engine"],
            "challenge": data["challenge"], "recorded": data["recorded_utc"]}


def render(data):
    payload = json.dumps(view_data(data), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    for char in "<>&":
        payload = payload.replace(char, f"\\u{ord(char):04x}")
    return PAGE.replace("<!--DATA-->", payload)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>BLANK policy explorer · DAX Counterexample Lab</title>
<style>
:root{color-scheme:light;--ink:#16322e;--mute:#51665e;--line:#cbd7ce;--green:#145b4d;--bg:#f5f7f2}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:var(--bg);font:15px/1.55 Inter,"Microsoft YaHei",sans-serif}
header{border-bottom:1px solid var(--line);background:#fff}header div,main{max-width:1120px;margin:auto;padding:0 clamp(16px,4vw,50px)}
header div{display:flex;align-items:center;gap:16px;min-height:51px;color:var(--mute);font-size:13px}header b{color:var(--green);font-size:17px}
main{padding-top:24px;padding-bottom:32px}h1,h2,h3,p{margin:0}h1{font-size:clamp(27px,4vw,41px);line-height:1.2;letter-spacing:-.04em}
h2{font-size:19px}h3{font-size:15px}p{margin-top:6px}.intro,.muted{color:var(--mute)}
.shortcuts{display:flex;gap:8px;flex-wrap:wrap;margin:13px 0 17px}
button,select{font:inherit;color:inherit;background:white;border:1px solid #96ac9e;border-radius:5px}
button{padding:5px 11px;color:var(--green);cursor:pointer;font-size:14px}button:hover,button[aria-pressed=true]{background:#deede3;border-color:#537d68}
section,.rule{background:white;border:1px solid var(--line);border-radius:9px;padding:16px 19px;margin:12px 0}
.pickers{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,.65fr) minmax(0,.85fr);gap:12px}
label{font-size:13px;font-weight:650;display:block}select{display:block;width:100%;margin-top:4px;padding:7px 3px}
:focus-visible{outline:3px solid #186a9a;outline-offset:3px}.note{font-size:14px;color:var(--mute);margin:10px 0 0}
.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:12px 0 10px}.cell{border-top:3px solid var(--line);padding:10px 12px;background:#f1f4ef;border-radius:3px}
.cell[data-kind=ref]{border-color:#426f69;background:#e7eee9}.cell[data-kind=pass]{border-color:#43836b;background:#eef5ef}
.cell[data-kind=mismatch],.cell[data-kind=error]{border-color:#b56740;background:#fbf0e8}
.cell h3,.cell small{font-size:13px}.value{font:650 clamp(21px,3vw,28px)/1.4 Inter,"Microsoft YaHei",sans-serif;overflow-wrap:anywhere;margin:4px 0}
.cell small{color:#46594f}.cell[data-kind=mismatch] small,.cell[data-kind=error] small{color:#83421e}
.grid{display:grid;grid-template-columns:1.2fr 1fr;gap:18px}.rule,.grid section{margin:0;min-width:0}.grid{margin:12px 0}
summary{cursor:pointer;color:var(--green);font-weight:650;overflow-wrap:anywhere}details+details{margin-top:8px}
details p{white-space:pre-wrap;overflow-wrap:anywhere}.meta{font-size:13px;color:var(--mute);overflow-wrap:anywhere}
.tablebox{max-height:340px;overflow:auto;margin:7px 0 10px}table{width:100%;border-collapse:collapse;text-align:left;font:13px/1.45 "Segoe UI",sans-serif}
th,td{border-bottom:1px solid #d9e2da;padding:6px 8px;white-space:nowrap}thead{background:#eef3ed;position:sticky;top:0}th small{display:block;color:var(--mute);font-weight:400}
footer{max-width:100%;color:var(--mute);font-size:12px;overflow-wrap:anywhere}#ledger-body{margin-top:11px}
@media(max-width:690px){.pickers{grid-template-columns:1fr 1fr}.pickers label:first-child{grid-column:1/-1}.grid{grid-template-columns:1fr;gap:10px}.cards{grid-template-columns:1fr 1fr}section,.rule{padding:13px}}
@media(max-width:375px){.pickers{grid-template-columns:1fr}.pickers label:first-child{grid-column:auto}.cell{padding:7px}.shortcuts{gap:5px}}
</style></head><body>
<header><div><b>DAX Counterexample Lab</b><span>BLANK policy study</span></div></header>
<main><h1>Should this cell show zero or BLANK?</h1>
<p class="intro">Choose a measure, ledger and filter. Each card shows what happened to the same cell under one treatment.</p>
<noscript>Enable JavaScript to browse these offline observations.</noscript>
<div class="shortcuts" aria-label="Worked examples"><button type="button" id="ex-zero">Task 05 · Orders without receipts</button><button type="button" id="ex-blank">Task 07 · Store with zero revenue</button></div>
<section aria-label="Select a cell"><div class="pickers"><label>Formula record<select id="sample"></select></label><label>Synthetic ledger<select id="ledger"></select></label>
<label>Filter<select id="scope"></select></label></div><p id="sample-id" class="meta"></p></section>
<section aria-labelledby="result-title"><h2 id="result-title">Cell results</h2><div id="results" class="cards" aria-live="polite" aria-atomic="true"></div>
<p id="explanation"></p></section>
<div class="grid"><section><h2>Why the rule selected this treatment</h2><p id="rule"></p><p id="evidence" class="note"></p></section>
<section><details><summary>Task description in English</summary><p id="contract"></p></details><p class="meta">Ratios are shown as percentages alongside their native numeric values.</p></section></div>
<section aria-labelledby="ledger-title"><h2 id="ledger-title">Transactions in this ledger</h2><p id="ledger-note"></p><details><summary>Original Chinese ledger note</summary><p id="original-ledger-note" lang="zh-CN"></p></details><div id="ledger-body"></div></section>
<footer id="source"></footer></main><script type="application/json" id="records"><!--DATA--></script><script>
"use strict";
const db=JSON.parse(document.getElementById("records").textContent);
const el=id=>document.getElementById(id);
const byId=new Map(db.samples.map(s=>[s.id,s]));
const kinds={draft:"First drafts",repair:"Archived revisions",control:"Reference measure"};
const arms={ordinary:"Numeric feedback",random:"Random counterexample",compact:"Compact counterexample",compiler:"Engine diagnostic"};
const models={"qwen-coder-7b":"Qwen Coder 7B","phi4-mini":"Phi-4 Mini",reference:"Reference measure"};
const fields={OrderID:"Order ID",OrderDate:"Order date",OrderAmount:"Order amount",PaymentID:"Receipt ID",ReceiptDate:"Receipt date",Amount:"Amount",CustomerID:"Customer ID",Status:"Status",Store:"Store",Date:"Date",Revenue:"Revenue",Cost:"Cost",SaleDate:"Sale date",RefundID:"Refund ID",RefundDate:"Refund date",PostedDate:"Posting date",Kind:"Type",CostAbs:"Absolute cost",RevenueAbs:"Absolute revenue",LineID:"Line ID"};
const tableNames={Sales:"Sales lines",Orders:"Orders",P:"Receipts",R:"Refunds",L:"Postings",D:"Calendar",Cutoff:"Observation cutoff"};
const labels=["Expected value","Original formula","Always replace BLANK","Apply the rule"];
const verdict={ref:"Business reference",pass:"Matches reference",mismatch:"Mismatch",error:"Execution failed"};
function node(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function options(select,items){select.replaceChildren(...items.map(([text,value])=>new Option(text,value)))}
function number(n){return Number(n.toPrecision(12)).toString()}
function sampleCaption(s){
  const arm=s.group==="repair"?" · "+(arms[s.id.split("-")[0]]||s.id.split("-")[0]):"";
  return "Task "+s.task+" · "+db.tasks[s.task].title+" · "+(models[s.model]||s.model)+arm;
}
function current(){const s=byId.get(el("sample").value);return [s,db.tasks[s.task]]}
function showSample(){
  const [s,t]=current();
  options(el("ledger"),t.cases.map((c,i)=>[(i===0?"Edge case":"Mixed case"),i]));
  el("sample-id").textContent=kinds[s.group]+" · "+s.id;
  el("contract").textContent=t.prompt;
  el("rule").textContent=(s.rule==="suggest"?"Replace BLANK with zero. ":"Keep the original formula. ")+s.reason_en;
  el("evidence").textContent=`Development checks returned BLANK instead of zero in ${s.evidence} cells. The measure passed ${s.controls} nonzero controls.`;
  showLedger();
}
function tabulate(columns,rows){
  const box=node("div",undefined,"tablebox");box.tabIndex=0;box.setAttribute("role","region");box.setAttribute("aria-label","Scrollable ledger rows");
  const tbl=node("table"),head=tbl.createTHead().insertRow(),body=tbl.createTBody();
  for(const col of columns){const th=node("th",fields[col]||col);th.scope="col";if(fields[col])th.append(node("small",col));head.append(th)}
  for(const row of rows){const tr=body.insertRow();for(const v of row)tr.append(node("td", v===null?"BLANK":String(v)))}
  box.append(tbl);return box;
}
function showTables(tables){
  const nodes=[];
  for(const [name,table] of Object.entries(tables)){
    const count=table.length??table.rows.length,fold=node("details");
    fold.append(node("summary",`${tableNames[name]||name} (${name}) · ${count} rows`));
    if(name==="D"){
      fold.append(node("p","One row per day starting on "+table.start+".","meta"));
      fold.addEventListener("toggle",()=>{
        if(!fold.open||fold.querySelector("table"))return;
        const date=new Date(table.start+"T00:00:00Z"),rows=[];
        for(let i=0;i<count;i++){rows.push([date.toISOString().slice(0,10)]);date.setUTCDate(date.getUTCDate()+1)}
        fold.append(tabulate(["Date"],rows));
      });
    }else{
      fold.append(tabulate(table.columns,table.rows));
      fold.open=name!=="Cutoff";
    }
    nodes.push(fold);
  }
  el("ledger-body").replaceChildren(...nodes);
}
function showLedger(){
  const [,t]=current(),c=t.cases[Number(el("ledger").value)];
  options(el("scope"),c.scopes.map((s,i)=>[s.label,i]));
  el("ledger-note").textContent=c.note_en;
  el("original-ledger-note").textContent=c.note;
  showTables(c.tables);showScope();
}
function showScope(){
  const [s,t]=current(),ci=Number(el("ledger").value),si=Number(el("scope").value),c=t.cases[ci],cell=c.scopes[si];
  const index=t.cases.slice(0,ci).reduce((sum,item)=>sum+item.scopes.length,si);
  const values=[["ref",cell.expected],...s.results.map(i=>db.vectors[i][index])];
  const ratio=["07","08","11","12"].includes(s.task);
  const cards=values.map(([kind,value],i)=>{
    const box=node("article",undefined,"cell");box.dataset.kind=kind;
    const v=kind==="error"?"Error":value===null?"BLANK":ratio?number(100*value)+"%":number(value);
    const detail=kind!=="error"&&value===null?"BLANK · ":ratio&&value!==null?"Native value "+number(value)+" · ":"";
    box.append(node("h3",labels[i]),node("div",v,"value"),node("small",detail+verdict[kind]));
    return box;
  });
  el("results").replaceChildren(...cards);
  el("explanation").textContent=cell.why;
  el("ex-zero").setAttribute("aria-pressed",String(s.id==="initial-qwen-coder-7b-05"&&ci===0&&si===0));
  el("ex-blank").setAttribute("aria-pressed",String(s.id==="gold-07"&&ci===0&&si===0));
}
for(const [group,label] of Object.entries(kinds)){
  const groupNode=node("optgroup");groupNode.label=label;
  const members=db.samples.filter(s=>s.group===group).sort((a,b)=>a.task.localeCompare(b.task)||a.id.localeCompare(b.id));
  for(const s of members)groupNode.append(new Option(sampleCaption(s),s.id));
  el("sample").append(groupNode);
}
function jump(id){el("sample").value=id;showSample()}
el("sample").addEventListener("change",showSample);el("ledger").addEventListener("change",showLedger);el("scope").addEventListener("change",showScope);
el("ex-zero").addEventListener("click",()=>jump("initial-qwen-coder-7b-05"));el("ex-blank").addEventListener("click",()=>jump("gold-07"));
el("source").textContent="Native engine "+db.engine+" · Recorded "+db.recorded+" · Ledger SHA-256 "+db.challenge;
jump("initial-qwen-coder-7b-05");
</script></body></html>
"""

"""Render an offline cell-level reader from the frozen v1.3 engine observations."""
from calendar import monthrange
from datetime import date, timedelta
from itertools import groupby
import json

from bench_data import reference
from benchdata.catalog import public_specs
from blank_challenge import challenge_cases
from daxlab import input_hash
from experiment import equal


STRATEGIES = ("original", "all_zero", "guarded")
INTRO = {
    "01": "门店行只数该店的不同客户，公司合计跨店去重。同一个人可同时出现在两家店。",
    "02": "只数所选日期内已付款、且有客户编号的不同买家。重复购买只计一人。",
    "03": "先用公司完整历史找出客户首购日，再检查他在所选日、所选店是否有首日交易。",
    "04": "按到账日汇总金额。订单的下单日可以落在另一个月。",
    "05": "先按下单日挑出订单，再累计这些订单在整个账本中的回款。",
    "06": "从账本起点累计到所选日期的最后一天，中间跳过的日子也计入。门店筛选仍然生效。",
    "07": "毛利率等于合计收入减合计成本，再除以合计收入。",
    "08": "销售增加收入和成本，退货减少两者。用净收入和净成本计算期间毛利率。",
    "09": "同一门店范围内，本月毛利率减上月毛利率，再乘 100 得到百分点变化。任一期收入为零时留空。",
    "10": "只加总所选退款日期内已经完成的退款金额。一单有多笔独立退款时，逐笔相加。",
    "11": "先按下单日选取订单，再统计其中曾有正额已完成退款的订单占比。一单多次退款仍只计一次。",
    "12": "观察截至日须比下单日晚至少 30 天。成熟订单中，只计下单日至第 30 天内有正额已完成退款的订单。",
}


def date_label(values):
    days = sorted(date.fromisoformat(day) for day in values)
    labels = []
    for _, consecutive in groupby(enumerate(days), key=lambda pair: pair[1].toordinal() - pair[0]):
        chunk = [day for _, day in consecutive]
        first, last = chunk[0], chunk[-1]
        if first.month == last.month and first.day == 1 and last.day == monthrange(last.year, last.month)[1]:
            labels.append(f"{first.month} 月")
        elif first == last:
            labels.append(f"{first.month}/{first.day}")
        else:
            labels.append(f"{first.month}/{first.day}–{last.month}/{last.day}")
    return "、".join(labels)


def describe_scope(scope):
    parts = []
    for f in scope["filters"]:
        if f["table"] == "D":
            parts.append(date_label(f["values"]))
        elif f["table"] == "Cutoff":
            parts.append("截至 " + date_label(f["values"]))
        else:
            parts.append("、".join({"East": "东店", "West": "西店"}.get(v, v) for v in f["values"]))
    return " · ".join(parts) or "全公司"


def explain(key, case, scope):
    tables = case["tables"]
    filters = {(f["table"], f["column"]): set(f["values"]) for f in scope["filters"]}
    days = filters.get(("D", "Date"), set())
    if key == "05":
        orders = {r["OrderID"] for r in tables["Orders"] if r["OrderDate"] in days}
        payments = [r["Amount"] for r in tables["P"] if r["OrderID"] in orders]
        return f"本期选中 {len(orders)} 张订单，在完整账本中找到 {len(payments)} 笔对应回款，合计 {sum(payments)}。"
    if key == "07":
        stores = filters.get(("Sales", "Store"))
        rows = [r for r in tables["Sales"] if r["SaleDate"] in days and (stores is None or r["Store"] in stores)]
        revenue = sum(r["Revenue"] for r in rows)
        cost = sum(r["Cost"] for r in rows)
        if not rows:
            return "所选范围没有销售明细，毛利率缺少分母，显示 BLANK。"
        if not revenue:
            return f"选中 {len(rows)} 笔明细，总成本 {cost}，总收入为 0。毛利率缺少有效分母，显示 BLANK。"
        return f"总收入 {revenue}，总成本 {cost}。用毛利 {revenue-cost} 除以收入 {revenue} 计算毛利率。"
    return INTRO[key]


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
    for t in public_specs():
        key = t["id"]
        ledgers = []
        for case in cases[key]:
            scopes = []
            for s in case["scopes"]:
                expected = reference(key, case, s)
                scopes.append({"id": s["id"], "label": describe_scope(s), "expected": expected,
                               "why": explain(key, case, s)})
            ledgers.append({"id": case["id"], "note": case["change"], "scopes": scopes,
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
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>逐格查账 · DAX 反例实验室</title>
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
<header><div><b>DAX 反例实验室</b><span>空值处理研究</span></div></header>
<main><h1>同一格报表，该填 0 还是留空？</h1>
<p class="intro">选一条公式，在同一份账本和筛选条件下，对照业务预期与三种处理的实际结果。</p>
<noscript>请在浏览器中启用 JavaScript 查看归档账本。</noscript>
<div class="shortcuts" aria-label="典型案例"><button type="button" id="ex-zero">题 05 · 无回款的订单</button><button type="button" id="ex-blank">题 07 · 零收入的门店</button></div>
<section aria-label="选择观察范围"><div class="pickers"><label>公式样本<select id="sample"></select></label><label>合成账本<select id="ledger"></select></label>
<label>筛选范围<select id="scope"></select></label></div><p id="sample-id" class="meta"></p></section>
<section aria-labelledby="result-title"><h2 id="result-title">该格结果</h2><div id="results" class="cards" aria-live="polite" aria-atomic="true"></div>
<p id="explanation"></p></section>
<div class="grid"><section><h2>规则为何这样处理</h2><p id="rule"></p><p id="evidence" class="note"></p></section>
<section><details><summary>查看原题的业务约定</summary><p id="contract"></p></details><p class="meta">金额、人数和百分点显示数值。比率同时显示百分比与引擎数值。</p></section></div>
<section aria-labelledby="ledger-title"><h2 id="ledger-title">这份账本中的交易</h2><p id="ledger-note"></p><div id="ledger-body"></div></section>
<footer id="source"></footer></main><script type="application/json" id="records"><!--DATA--></script><script>
"use strict";
const db=JSON.parse(document.getElementById("records").textContent);
const el=id=>document.getElementById(id);
const byId=new Map(db.samples.map(s=>[s.id,s]));
const kinds={draft:"模型初稿",repair:"归档修订",control:"正确参考"};
const arms={ordinary:"普通数值反馈",random:"随机反例",compact:"短反例",compiler:"引擎错误反馈"};
const models={"qwen-coder-7b":"Qwen Coder 7B","phi4-mini":"Phi-4 Mini",reference:"正确参考"};
const fields={OrderID:"订单号",OrderDate:"下单日",OrderAmount:"订单金额",PaymentID:"回款号",ReceiptDate:"到账日",Amount:"金额",CustomerID:"客户编号",Status:"状态",Store:"门店",Date:"日期",Revenue:"收入",Cost:"成本",SaleDate:"销售日",RefundID:"退款号",RefundDate:"退款日",PostedDate:"入账日",Kind:"类型",CostAbs:"成本绝对额",RevenueAbs:"收入绝对额",LineID:"行号"};
const tableNames={Sales:"销售明细",Orders:"订单",P:"回款",R:"退款",L:"入账明细",D:"日期表",Cutoff:"观察截至日"};
const labels=["业务预期","保留原式","全部补零","按规则处理"];
const verdict={ref:"业务参考值",pass:"与预期一致",mismatch:"与预期不符",error:"引擎未返回数值"};
function node(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function options(select,items){select.replaceChildren(...items.map(([text,value])=>new Option(text,value)))}
function number(n){return Number(n.toPrecision(12)).toString()}
function sampleCaption(s){
  const arm=s.group==="repair"?" · "+(arms[s.id.split("-")[0]]||s.id.split("-")[0]):"";
  return "题 "+s.task+" · "+db.tasks[s.task].title+" · "+(models[s.model]||s.model)+arm;
}
function current(){const s=byId.get(el("sample").value);return [s,db.tasks[s.task]]}
function showSample(){
  const [s,t]=current();
  options(el("ledger"),t.cases.map((c,i)=>[(i===0?"边界账本":"混合账本"),i]));
  el("sample-id").textContent=kinds[s.group]+" · "+s.id;
  el("contract").textContent=t.prompt;
  el("rule").textContent=(s.rule==="suggest"?"规则建议补零。":"规则保留原式。")+s.reason;
  el("evidence").textContent="开发检查中，应得 0 却返回 BLANK 的有 "+s.evidence+" 格，算对的非零对照有 "+s.controls+" 格。";
  showLedger();
}
function tabulate(columns,rows){
  const box=node("div",undefined,"tablebox");box.tabIndex=0;box.setAttribute("role","region");box.setAttribute("aria-label","账本行，可滚动");
  const tbl=node("table"),head=tbl.createTHead().insertRow(),body=tbl.createTBody();
  for(const col of columns){const th=node("th",fields[col]||col);th.scope="col";if(fields[col])th.append(node("small",col));head.append(th)}
  for(const row of rows){const tr=body.insertRow();for(const v of row)tr.append(node("td", v===null?"空值":String(v)))}
  box.append(tbl);return box;
}
function showTables(tables){
  const nodes=[];
  for(const [name,table] of Object.entries(tables)){
    const count=table.length??table.rows.length,fold=node("details");
    fold.append(node("summary",(tableNames[name]||name)+" "+name+" · "+count+" 行"));
    if(name==="D"){
      fold.append(node("p","从 "+table.start+" 起每日一行。","meta"));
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
  el("ledger-note").textContent=c.note+"。";
  showTables(c.tables);showScope();
}
function showScope(){
  const [s,t]=current(),ci=Number(el("ledger").value),si=Number(el("scope").value),c=t.cases[ci],cell=c.scopes[si];
  const index=t.cases.slice(0,ci).reduce((sum,item)=>sum+item.scopes.length,si);
  const values=[["ref",cell.expected],...s.results.map(i=>db.vectors[i][index])];
  const ratio=["07","08","11","12"].includes(s.task);
  const cards=values.map(([kind,value],i)=>{
    const box=node("article",undefined,"cell");box.dataset.kind=kind;
    const v=kind==="error"?"执行错误":value===null?"BLANK":ratio?number(100*value)+"%":number(value);
    const detail=kind!=="error"&&value===null?"空值 · ":ratio&&value!==null?"引擎值 "+number(value)+" · ":"";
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
el("source").textContent="原生引擎 "+db.engine+" · 归档时间 "+db.recorded+" · 账本 SHA-256 "+db.challenge;
jump("initial-qwen-coder-7b-05");
</script></body></html>
"""

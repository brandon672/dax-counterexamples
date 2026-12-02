"""Build the offline, per-draft comparison view of the paired-feedback experiment."""
from collections import defaultdict
from difflib import SequenceMatcher
import json

from benchdata.catalog import public_specs


ARMS = ("generic", "located", "codex")
SPLITS = ("transfer", "heldout", "base", "dev", "probe")
DEFAULT = "initial-qwen-coder-7b-02"


def formula_diff(original, revision):
    """Show whole-line changes, with deletions before insertions in each replaced block."""
    before, after = original.splitlines(), revision.splitlines()
    diff = []
    for op, start, end, new_start, new_end in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if op == "equal":
            diff.extend("  " + line for line in before[start:end])
        else:
            diff.extend("- " + line for line in before[start:end])
            diff.extend("+ " + line for line in after[new_start:new_end])
    return diff


def render_comparison(rows, parents):
    catalog = {r["id"]: r for r in public_specs()}
    grouped = defaultdict(dict)
    for r in rows:
        if r["arm"] not in ARMS or r["arm"] in grouped[r["parent"]]:
            raise ValueError("Duplicate or unknown arm in formula comparison")
        grouped[r["parent"]][r["arm"]] = r
    items = []
    if any(not {"generic", "located"} <= group.keys() for group in grouped.values()):
        raise ValueError("Missing rule-based comparison")
    for parent, group in sorted(grouped.items(), key=lambda pair: (pair[1]["generic"]["task"], pair[0])):
        initial = parents[parent]
        task = catalog[group["generic"]["task"]]
        arms = []
        observations = []
        for arm in ARMS:
            if arm not in group:
                continue
            row = group[arm]
            diff = formula_diff(initial, row["expression"])
            arms.append({"arm": arm, "feedback": row["feedback"], "expression": row["expression"],
                         "raw": row["raw"], "extracted": row["extracted"], "diff": diff,
                         "shared": row["shared_control"],
                         "outcomes": [row[k] for k in ("execution_pass", "development_pass",
                                                        "heldout_pass", "transfer_pass")]})
            checks = {(c["split"], c["case"], c["scope"]): c for c in row["checks"]}
            if not checks or len(checks) != len(row["checks"]):
                raise ValueError("An observation was missing or repeated")
            observations.append(checks)
        keys = set(observations[0])
        if any(keys != other.keys() for other in observations[1:]):
            raise ValueError("Mismatched observation grids")
        cells = []
        for k in sorted(keys, key=lambda key: (SPLITS.index(key[0]), key[1], key[2])):
            ref = observations[0][k]["expected"]
            if any(by_key[k]["expected"] != ref for by_key in observations[1:]):
                raise ValueError("Unequal reference values for a matched observation")
            cells.append({"split": k[0], "case": k[1], "scope": k[2], "expected": ref,
                          "values": [[by_key[k]["state"], by_key[k]["actual"]] for by_key in observations]})
        focus = next((i for i, c in enumerate(cells) if len({tuple(v) for v in c["values"]}) > 1), 0)
        items.append({"id": parent, "task": task["id"], "title": task["title"], "prompt": task["prompt"],
                      "model": group["generic"]["model"], "original": initial, "arms": arms,
                      "cells": cells, "focus": focus})
    if not items:
        raise ValueError("No recorded comparisons")
    payload = json.dumps({"items": items, "default": DEFAULT}, ensure_ascii=False, allow_nan=False,
                         separators=(",", ":"))
    # HTML's raw-text parser detects a closing script tag even inside a JSON string.
    for char in "<>&":
        payload = payload.replace(char, f"\\u{ord(char):04x}")
    return PAGE.replace("<!--DATA-->", payload)


PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>同一初稿的反馈对照 · DAX 反例实验室</title>
<style>
:root{color-scheme:light;--ink:#173532;--muted:#526762;--line:#d0dcd2;--teal:#14574c;--paper:#f5f7f1;--rust:#863f22}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 Inter,"Segoe UI","Microsoft YaHei",sans-serif}
header{border-bottom:1px solid var(--line);background:white}header div,main{max-width:1240px;margin:auto;padding:0 clamp(14px,4vw,54px)}
header div{display:flex;align-items:center;gap:14px;min-height:55px;color:var(--muted);font-size:13px}header b{font-size:18px;color:var(--teal)}
main{padding-top:30px;padding-bottom:42px}h1{font-size:clamp(27px,4vw,43px);line-height:1.2;margin:0 0 10px;letter-spacing:-.045em}
h2{font-size:20px;margin:0 0 10px}h3{font-size:18px;margin:0}p{margin:0 0 12px}
.lead{color:var(--muted)}.panel,.arm{border:1px solid var(--line);border-radius:10px;background:#fff;padding:18px;min-width:0}
.panel,.revisions{margin-top:16px}.arm{border-top:3px solid #4c836f}.arm[data-arm=generic]{border-top-color:#92a99b}
.arm[data-arm=codex]{border-top-color:#315c7b}.arms{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,275px),1fr));gap:12px}
.pick,.selectors{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.pick{margin:20px 0 14px}
label{color:#354d48;font-size:14px;font-weight:650}select{display:block;width:100%;max-width:100%;min-width:0;color:var(--ink);background:white;padding:8px 30px 8px 10px;
border:1px solid #9bafa3;border-radius:5px;font:inherit}.pick label{white-space:nowrap}.pick select{width:min(560px,100%)}
.selectors label{display:grid;gap:3px;max-width:100%}.selectors label:last-of-type{flex:1;min-width:min(290px,100%)}
:focus-visible{outline:3px solid #589f84;outline-offset:3px}.minor,.shared{color:var(--muted);font-size:13px}.shared{background:#f0f4ef;padding:5px 8px;border-radius:4px;margin-top:8px}
pre{margin:7px 0;font:13px/1.5 "Cascadia Code",Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;tab-size:4}
.dax{background:#193b36;color:#f1f7ed;padding:12px;border-radius:6px}.feedback,.raw,.change{background:#f2f5ef;border:1px solid #d9e3d9;padding:10px;border-radius:5px}
.feedback{font-family:inherit;font-size:14px;line-height:1.6}.field{margin:12px 0 0;font-size:13px;font-weight:650;color:#425e53}
summary{cursor:pointer;color:var(--teal);font-weight:650;overflow-wrap:anywhere}details{margin-top:10px}
.change span{display:block}.added{background:#d8ebdb;color:#144b2c}.removed{background:#f1e4dc;color:#713b29}
.outcomes{display:grid;grid-template-columns:1fr auto;gap:3px 9px;border-top:1px solid var(--line);padding-top:10px;margin-top:13px;font-size:13px}
.yes{color:#1f6542}.no{color:var(--rust)}.comparison{width:100%;border-collapse:collapse;margin-top:10px;text-align:left;table-layout:fixed}
td,th{padding:8px 6px;overflow-wrap:anywhere;vertical-align:top;border-bottom:1px solid #dce4dc}th{font-size:13px;background:#f3f6ef}
#case-note{margin:10px 0 0;color:var(--muted)}#prompt{white-space:pre-wrap;overflow-wrap:anywhere;margin:7px 0 0}
@media(max-width:600px){main{padding-top:22px}.panel,.arm{padding:13px}.pick{gap:5px}.selectors{display:grid;grid-template-columns:minmax(0,1fr)}td,th{padding:7px 4px}}
</style></head><body>
<header><div><b>DAX 反例实验室</b><span>修复实验</span></div></header>
<main><h1>不同反馈怎样改变同一条公式？</h1>
<p class="lead">选择一条运行失败的初稿，比较修订后的公式，再查看它们在同一组交易和筛选上的结果。</p>
<noscript>此交互页需要浏览器允许本地 JavaScript。</noscript>
<div class="pick"><label for="draft">选择初稿</label><select id="draft"></select></div>
<section class="panel" aria-labelledby="draft-title"><h2 id="draft-title">初稿</h2><pre class="dax" id="original"></pre>
<details><summary>查看原题业务口径</summary><p id="prompt"></p></details></section>
<section class="revisions" aria-labelledby="repair-title"><h2 id="repair-title">各组如何修改</h2>
<div id="revisions" class="arms"></div></section>
<section class="panel" aria-labelledby="scope-title"><h2 id="scope-title">核对同一格引擎结果</h2>
<div class="selectors"><label>数据划分<select id="split"></select></label><label>账本 / 筛选<select id="cell"></select></label></div>
<p id="case-note"></p>
<table class="comparison"><thead><tr><th scope="col">反馈条件</th><th scope="col">引擎实得</th><th scope="col">与参考对照</th></tr></thead><tbody id="values"></tbody></table>
</section></main>
<script type="application/json" id="records"><!--DATA--></script>
<script>
"use strict";
const records=JSON.parse(document.getElementById("records").textContent);
const el=id=>document.getElementById(id);
const titles={generic:"通用通知",located:"规则定位",codex:"Codex 代拟"};
const metrics=["全范围可执行","开发检查全过","公开留出全过","新增账本全过"];
const splitNames={transfer:"新增账本",heldout:"公开留出",base:"基准",dev:"开发",probe:"删行探针"};
function node(tag,text,style){
  const element=document.createElement(tag);
  if(text!==undefined)element.textContent=text;
  if(style)element.className=style;
  return element;
}
function detail(title,child){
  const box=node("details");
  box.append(node("summary",title),child);
  return box;
}
function option(select,text,value){select.add(new Option(text,value));}
function val(value){return value===null?"BLANK":String(value);}
let current;
function card(arm){
  const box=node("article",undefined,"arm");
  box.dataset.arm=arm.arm;
  box.append(node("h3",titles[arm.arm]));
  if(arm.shared)box.append(node("p","未定位到具体问题，复用通用组同一份回答。","shared"));
  if(arm.arm==="codex")box.append(node("p","项目发起人委托 Codex 起草。","minor"));
  box.append(node("p","收到的反馈","field"),node("pre",arm.feedback,"feedback"));
  box.append(node("p","修订后的 DAX","field"),node("pre",arm.extracted?arm.expression:"未能提取可执行公式","dax"));
  if(arm.extracted){
    if(arm.expression===current.original)box.append(node("p","提取后的公式与初稿逐字相同。","minor"));
    else{
      const diff=node("pre",undefined,"change");
      for(const line of arm.diff){
        const mark=line.slice(0,2);
        diff.append(node("span",line,mark==="+ "?"added":mark==="- "?"removed":undefined));
      }
      box.append(detail("逐行比较（＋新增 / −删除）",diff));
    }
  }
  box.append(detail("模型原回答",node("pre",arm.raw,"raw")));
  const flags=node("div",undefined,"outcomes");
  metrics.forEach((label,i)=>flags.append(node("span",label),node("strong",arm.outcomes[i]?"通过":"未通过",arm.outcomes[i]?"yes":"no")));
  box.append(flags);
  return box;
}
function showCell(){
  const c=current.cells[Number(el("cell").value)];
  el("case-note").textContent="业务参考值 · "+val(c.expected);
  el("values").replaceChildren();
  current.arms.forEach((arm,i)=>{
    const [state,actual]=c.values[i], tr=node("tr");
    const unavailable=!arm.extracted||state==="error";
    const judgment=!arm.extracted?"提取失败":state==="error"?"执行失败":state==="pass"?"一致":"数值差异";
    tr.append(node("td",titles[arm.arm]),node("td",unavailable?"无返回值":val(actual)),node("td",judgment,state==="pass"?"yes":"no"));
    el("values").append(tr);
  });
}
function setCells(focus){
  const split=el("split").value;
  el("cell").replaceChildren();
  current.cells.forEach((c,i)=>{if(c.split===split)option(el("cell"),c.case+" / "+c.scope,i);});
  if(focus!==undefined)el("cell").value=String(focus);
  showCell();
}
function showDraft(){
  current=records.items.find(p=>p.id===el("draft").value);
  el("draft-title").textContent="题 "+current.task+" · "+current.title+" · "+current.model;
  el("original").textContent=current.original||"初稿未提取到表达式";
  el("prompt").textContent=current.prompt;
  el("revisions").replaceChildren(...current.arms.map(card));
  el("split").replaceChildren();
  for(const code of new Set(current.cells.map(c=>c.split)))option(el("split"),splitNames[code],code);
  el("split").value=current.cells[current.focus].split;
  setCells(current.focus);
}
for(const p of records.items)option(el("draft"),p.task+" · "+p.title+" · "+p.model,p.id);
if(records.items.some(p=>p.id===records.default))el("draft").value=records.default;
el("draft").addEventListener("change",showDraft);
el("split").addEventListener("change",()=>setCells());
el("cell").addEventListener("change",showCell);
showDraft();
</script></body></html>
"""

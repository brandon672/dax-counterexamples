"use strict";

const $ = id => document.getElementById(id);
const token = document.querySelector('meta[name="dax-token"]').content;
const bytes = s => new TextEncoder().encode(s).length;
const labels = {
  idle_entity_extension:"Idle entity", idle_date_extension:"Idle date",
  cross_entity_consolidation:"Entity totals", cross_date_consolidation:"Date totals",
  empty_or_filtered_out_scope:"Empty or filtered scope",
  out_of_window_or_inactive_relation:"Date windows and relationships",
  superseded_or_duplicate_grain:"Repeated or superseded rows"
};
const drafts = new Map();
let options, selected, currentTemplate, pending, revision = 0, busy = false, valid = false;
const human = value => value.replaceAll("_"," ").replace(/^./, c=>c.toUpperCase());
function text(tag, value, cls="") {
  const node = document.createElement(tag);
  node.textContent = value;
  node.className = cls;
  return node;
}

async function api(path, data) {
  const init = data === undefined ? {} : {
    method:"POST", headers:{"Content-Type":"application/json","X-DAX-Token":token},
    body:JSON.stringify(data)
  };
  const response = await fetch(path, init);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "The local request failed.");
  return result;
}

function contract(spec) {
  const display = $("contract");
  display.replaceChildren();
  if (!spec) return;
  const {schema, relationships, axioms} = spec;
  display.append(text("h3", "Axioms"));
  for (const law of axioms) display.append(text("span",human(law),"axiom"));
  const detail = document.createElement("details");
  detail.open = selected !== "custom";
  detail.append(text("summary", Object.keys(schema).length+" tables · "+relationships.length+" relationships"));
  for (const [table, cols] of Object.entries(schema)) {
    detail.append(text("h3",table),text("p",Object.keys(cols).join(" · "),"columns"));
  }
  detail.append(text("h3","Filter paths"));
  for (const link of relationships) {
    const arrow = [link.direction,link.crossFilteringBehavior].includes("bothDirections") ? " ↔ " : " → ";
    const role = (link.active ?? link.isActive ?? true) ? "" : " · inactive";
    detail.append(text("p",link.toTable+"["+link.toColumn+"]"+arrow+
                            link.fromTable+"["+link.fromColumn+"]"+role,"columns"));
  }
  display.append(detail);
}

function renderSignals(ranking) {
  const root = $("risks");
  root.replaceChildren();
  const active = ranking.filter(item=>item.score > 0);
  if (!active.length) root.append(text("p","No structural signal matched. Other errors may still be present."));
  for (const item of active) {
    const row = text("div","","signal");
    const head = text("div","","signal-head");
    head.append(text("strong", labels[item.family] || human(item.family)),text("small",item.score+" / 3"));
    const list = document.createElement("ul");
    for (const reason of item.reasons) list.append(text("li", reason));
    row.append(head,list);
    root.append(row);
  }
}

function controls() {
  for (const id of ["task","schema","browse","upload","budget","bounded","formula"]) {
    $(id).disabled = busy || !options;
  }
  for (const button of $("templates").children) button.disabled = busy;
  $("reset").disabled = busy || selected !== "custom" ||
    ($("schema").value === currentTemplate.schema && $("formula").value === currentTemplate.formula);
  $("run").disabled = !valid || busy || !options?.enabled;
}

function input() {
  const custom = selected === "custom";
  const formula = $("formula").value;
  const schema = $("schema").value;
  if (!formula.trim()) throw new Error("Paste a measure or expression to inspect its structure.");
  if (formula.includes("\0")) throw new Error("Remove the null character in the expression.");
  if (bytes(formula) > 24576) throw new Error("The measure exceeds 24 KiB.");
  if (custom && bytes(schema) > 32768) throw new Error("The schema exceeds 32 KiB.");
  if (!$("budget").checkValidity()) throw new Error("Enter a whole number from 1 to 60.");
  const query = {formula,budget:$("budget").valueAsNumber,...(custom ? {schema} : {task:selected})};
  if (!$("boundLabel").hidden && $("bounded").value) query.bounded = Number($("bounded").value);
  if (bytes(JSON.stringify(query)) > 96 * 1024) throw new Error("The request exceeds 96 KiB.");
  return query;
}

function diagnose() {
  valid = false;
  controls();
  const id = ++revision;
  clearTimeout(pending);
  $("outcome").hidden = true;
  $("report").removeAttribute("src");
  $("scan").textContent = "Checking…";
  $("risks").replaceChildren();
  if (selected === "custom") contract(null);
  pending = setTimeout(async()=>{
    try {
      const query = input();
      const result = await api("/api/probe/risks", query);
      if (id !== revision) return;
      if (!result.valid) throw new Error(result.error);
      if (query.schema) contract(JSON.parse(query.schema.replace(/^\uFEFF/, "")));
      $("measureName").textContent = result.measure_name || "";
      renderSignals(result.ranking);
      $("scan").textContent = "Live · local";
      valid = true;
    } catch (error) {
      if (id !== revision) return;
      $("measureName").textContent = "";
      $("scan").textContent = "Check input";
      $("risks").replaceChildren(text("p",error.message,"attention"));
    }
    controls();
  },150);
}

function select(key, template = currentTemplate) {
  if (selected) {
    const saved = {formula:$("formula").value};
    if (selected === "custom") saved.schema = $("schema").value;
    drafts.set(selected === "custom" ? currentTemplate.id : selected, saved);
  }
  currentTemplate = template;
  selected = key;
  $("task").value = key;
  const task = options.tasks.find(t=>t.id===key);
  $("custom").hidden = !!task;
  $("boundLabel").hidden = !task?.bounded;
  $("bounded").value = "";
  $("measureName").textContent = "";
  $("formula").placeholder = task ? "Paste Measure = … or an expression for "+task.model.measure_table+"…" :
    "Paste Measure = … or a DAX expression…";
  if (task) {
    $("formula").value = drafts.get(key)?.formula || "";
  } else {
    const draft = drafts.get(template.id) || template;
    $("schema").value = draft.schema;
    $("formula").value = draft.formula;
    $("fileStatus").className = "";
    $("fileStatus").textContent = "Paste or upload up to 32 KiB. Each template keeps its edits until you leave this page.";
    for (const button of $("templates").children) {
      button.setAttribute("aria-pressed", String(button.dataset.template === template.id));
    }
  }
  contract(task ? {...task.model, axioms:task.axioms} : null);
  $("engine").textContent = !options.enabled ? "Native search requires Power BI Desktop on Windows. Static checks run locally." :
    task?.bounded ? "After a miss, a bounded check can test all cases in a small domain. It may take several minutes." :
    "Each probe compares two or three contexts in the local Power BI engine.";
  diagnose();
}

function reset() {
  if (!confirm("Replace the current schema and measure with the original "+currentTemplate.title+" example?")) return;
  $("schema").value = currentTemplate.schema;
  $("formula").value = currentTemplate.formula;
  $("fileStatus").className = "";
  $("fileStatus").textContent = currentTemplate.title+" restored. Paste or upload a contract up to 32 KiB.";
  diagnose();
}

async function upload() {
  const file = $("upload").files[0];
  $("upload").value = "";
  if (!file) return;
  const id = revision;
  try {
    if (file.size > 32768) throw new Error("The file exceeds 32 KiB.");
    const raw = new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
    if (busy || id !== revision) return;
    $("schema").value = raw;
    $("fileStatus").textContent = "Loaded "+file.name+".";
    $("fileStatus").className = "";
    diagnose();
  } catch (error) {
    if (busy || id !== revision) return;
    $("fileStatus").className = "attention";
    $("fileStatus").textContent = error.message+" The current schema is unchanged.";
  }
}

function status(kind, title, note) {
  $("outcome").hidden = false;
  $("summary").dataset.status = kind;
  $("resultTitle").textContent = title;
  $("resultText").textContent = note;
  $("links").hidden = true;
  $("report").hidden = true;
}

async function run() {
  if ($("run").disabled) return;
  busy = true;
  controls();
  $("run").textContent = "Running…";
  status("running","Searching filter contexts","The local engine will minimize the first semantic violation.");
  try {
    const job = await api("/api/probe/run",input());
    let state;
    do {
      await new Promise(done=>setTimeout(done,700));
      state = await api("/api/jobs/"+job.id);
    } while (state.status === "running");
    if (state.status !== "reviewed") throw new Error(state.message || "Incomplete native run.");
    const s = state.summary;
    const found = s.status === "violation";
    const title = found ? human(s.axiom)+" violated" : s.status === "runtime_error" ?
      "The measure failed to execute" : "No violation in the tested contexts";
    const detail = found ? s.checks+" single deletions checked." : "A limited search cannot establish correctness.";
    status(found || s.status === "runtime_error" ? "findings" : "passed",title,
           s.steps+" adaptive "+(s.steps===1 ? "probe" : "probes")+". "+detail);
    $("open").href = state.report;
    $("html").href = state.report+"?download=1";
    $("archive").href = state.archive;
    $("links").hidden = false;
    $("report").src = state.report;
    $("report").hidden = false;
  } catch (error) {
    status("error","Search incomplete",error.message);
  } finally {
    busy = false;
    $("run").textContent = "Run native search";
    controls();
    $("outcome").scrollIntoView({block:"start"});
  }
}

$("task").addEventListener("change",()=>select($("task").value));
$("reset").addEventListener("click",reset);
$("browse").addEventListener("click",()=>$("upload").click());
$("upload").addEventListener("change",upload);
$("schema").addEventListener("input",()=>{
  $("fileStatus").className = "";
  $("fileStatus").textContent = "Editing model contract · 32 KiB limit.";
  diagnose();
});
for (const id of ["formula","budget","bounded"]) $(id).addEventListener("input",diagnose);
$("run").addEventListener("click",run);
$("formula").addEventListener("keydown",event=>{
  if ((event.ctrlKey || event.metaKey) && event.key==="Enter") {
    event.preventDefault();
    run();
  }
});
(async()=>{
  try {
    options = await api("/api/probe/options");
    for (const task of options.tasks) $("task").append(new Option(task.id+" · "+task.title,task.id));
    for (const item of options.templates) {
      const button = text("button",item.title);
      button.type = "button";
      button.dataset.template = item.id;
      const schema = typeof item.schema === "string" ? item.schema : JSON.stringify(item.schema,null,2);
      const template = {...item, schema};
      currentTemplate ??= template;
      button.addEventListener("click",()=>{
        if (currentTemplate !== template) select("custom",template);
      });
      $("templates").append(button);
    }
    select("custom");
  } catch (error) {
    $("scan").textContent = "Unavailable";
    $("risks").textContent = error.message;
  }
})();

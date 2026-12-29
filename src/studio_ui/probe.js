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
const rules = new Map();
const matrixRules = new Map();
let options, selected, currentTemplate, pending, revision = 0, busy = false, valid = false;
let imported, importing = false, rulesReady = false;
const human = value => value.replaceAll("_"," ").replace(/^./, c=>c.toUpperCase());
function text(tag, value, cls="") {
  const node = document.createElement(tag);
  node.textContent = value;
  node.className = cls;
  return node;
}

async function api(path, data) {
  const file = data instanceof ArrayBuffer;
  const init = data === undefined ? {} : {
    method:"POST", headers:{"Content-Type":file ? "application/octet-stream" : "application/json","X-DAX-Token":token},
    body:file ? data : JSON.stringify(data)
  };
  const response = await fetch(path, init);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "The local request failed.");
  return result;
}

function buildRules() {
  for (const [law, title, note] of [
    ["idle_member_invariance", "Idle members", "An empty member leaves the value unchanged."],
    ["additive_partition", "Additive totals", "The two parts sum to the total."],
    ["non_negative_subadditivity", "Distinct counts", "The total falls between the larger count and their sum."],
    ["convex_combination_bounds", "Means and ratios", "With positive weights, the total lies between the parts."]
  ]) {
    const row = text("div","","rule");
    const check = document.createElement("input");
    check.type = "checkbox";
    check.id = "rule-"+law;
    check.value = law;
    const description = text("small", note);
    description.id = "note-"+law;
    check.setAttribute("aria-describedby", description.id);
    const label = text("label",title);
    label.htmlFor = check.id;
    label.prepend(check);
    const axis = document.createElement("select");
    axis.id = "axis-"+law;
    axis.setAttribute("aria-label",title+" scope");
    axis.add(new Option("Both axes","both"));
    axis.add(new Option("Entity only","entity"));
    axis.add(new Option("Date only","date"));
    row.append(label,axis,description);
    $("ruleList").append(row);
    rules.set(law,{check,axis});
  }
  for (const [law, title, note] of [
    ["grouping_invariance", "Grouped values", "Grouping by a store, date or both leaves the filtered value unchanged."],
    ["subtotal_consistency", "Subtotals and totals", "A matrix rollup agrees with the same selection in a slicer."],
    ["hierarchy_rollup_consistency", "Hierarchy rollups", ""]
  ]) {
    const row = text("div","","rule");
    const check = document.createElement("input");
    check.type = "checkbox";
    check.id = "matrix-"+law;
    check.value = law;
    const description = text("small",note);
    description.id = "note-"+law;
    check.setAttribute("aria-describedby",description.id);
    const label = text("label",title);
    label.htmlFor = check.id;
    label.prepend(check);
    row.append(label,description);
    $("matrixList").append(row);
    matrixRules.set(law,{check,description});
  }
}

function readModel() {
  return JSON.parse($("schema").value.replace(/^\uFEFF/, ""));
}

function formatModel(spec) {
  const pretty = JSON.stringify(spec,null,2);
  return bytes(pretty) <= 32768 ? pretty : JSON.stringify(spec);
}

function syncRules() {
  const scopes = new Map();
  const hint = $("ruleHint");
  let shapes = [], levels = [];
  try {
    const spec = readModel();
    if (!Array.isArray(spec?.axioms)) throw new Error();
    for (const value of spec.axioms) {
      const [law,axis] = value.split("@");
      if (!rules.has(law) || scopes.has(law) ||
          ![law,law+"@entity",law+"@date"].includes(value)) throw new Error();
      scopes.set(law,axis || "both");
    }
    shapes = spec.query_axioms === undefined ? [] : spec.query_axioms;
    if (!Array.isArray(shapes) || shapes.some(k => !matrixRules.has(k)) ||
        new Set(shapes).size !== shapes.length) throw new Error();
    if (Array.isArray(spec.hierarchy) && spec.hierarchy.every(level =>
        Array.isArray(level) && level.length === 2 && level.every(v=>typeof v==="string"))) {
      levels = spec.hierarchy.map(([t,c])=>t+"["+c+"]");
    }
    const name = key => Array.isArray(spec.axes?.[key]) ? spec.axes[key][0] : null;
    hint.textContent = scopes.size ?
      "Entity · "+(name("entity") || "E")+"   /   Date · "+(name("date") || "D") :
      "Choose at least one rule for this measure.";
    rulesReady = true;
  } catch {
    // A partial edit stays intact until the JSON and its rule names are readable.
    scopes.clear();
    shapes = [];
    rulesReady = false;
    hint.textContent = "Check the JSON and its axioms list to enable the selectors.";
  }
  hint.classList.toggle("attention",!scopes.size);
  for (const [law, {check,axis}] of rules) {
    check.checked = scopes.has(law);
    axis.value = scopes.get(law) || "both";
    axis.disabled = !check.checked;
  }
  for (const [law, {check,description}] of matrixRules) {
    check.checked = shapes.includes(law);
    if (law === "hierarchy_rollup_consistency") {
      // Keep an orphaned selection editable after someone removes a level in JSON.
      check.disabled = levels.length < 2 && !check.checked;
      description.textContent = levels.length >= 2 ? levels.join(" → ") :
        "Declare a hierarchy in the schema to compare parent and leaf levels.";
    }
  }
}

function applyRules() {
  if (!rulesReady) return;
  const spec = readModel();
  // Keep the author's order when changing the scope of an existing rule.
  const order = new Set([...spec.axioms.map(value=>value.split("@")[0]), ...rules.keys()]);
  spec.axioms = [];
  for (const law of order) {
    const {check,axis} = rules.get(law);
    if (check.checked) spec.axioms.push(axis.value === "both" ? law : law+"@"+axis.value);
  }
  const queryOrder = new Set([...(spec.query_axioms || []), ...matrixRules.keys()]);
  const enabled = [...queryOrder].filter(law=>matrixRules.get(law).check.checked);
  if (enabled.length) spec.query_axioms = enabled;
  else delete spec.query_axioms;
  $("schema").value = formatModel(spec);
  diagnose();
}

function contract(spec) {
  const display = $("contract");
  display.replaceChildren();
  if (!spec) return;
  const {schema, relationships, axioms} = spec;
  if (selected !== "custom") {
    display.append(text("h3", "Axioms"));
    for (const law of axioms) display.append(text("span",human(law),"axiom"));
  }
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

function previewConditions(result) {
  const {conditions,unsupported} = result;
  if (!conditions) return;
  const aware = $("generator").value === "conditioned-v1";
  $("conditionTitle").textContent = "Row conditions · "+conditions.length+" recognized";
  $("conditionHint").textContent = !aware ? "Random rows follow the schema without using these conditions." :
    conditions.length ? "The generator targets these values within the model’s allowed domains." :
    "Without a recognized condition, the generator samples from the schema.";
  const list = $("conditionList");
  list.replaceChildren(...conditions.map(c=>text("li",c)));
  for (const reason of unsupported) list.append(text("li","Unresolved · "+reason,"attention"));
  list.hidden = !list.childElementCount;
  $("conditionPreview").hidden = false;
}

function controls() {
  const locked = busy || importing || !options;
  for (const id of ["task","schema","browse","upload","budget","generator","bounded","formula","measures"]) {
    $(id).disabled = locked;
  }
  $("rules").disabled = locked || !rulesReady;
  $("matrixRules").disabled = locked || !rulesReady;
  $("preview").disabled = busy || importing;
  for (const button of $("templates").children) button.disabled = locked;
  $("reset").disabled = locked || selected !== "custom" ||
    ($("schema").value === currentTemplate.schema && $("formula").value === currentTemplate.formula);
  $("run").disabled = !valid || locked || !options?.enabled;
}

function input() {
  const custom = selected === "custom";
  const formula = $("formula").value;
  const schema = $("schema").value;
  if (!formula.trim()) throw new Error($("measurePicker").hidden ?
    "Paste a measure or expression to inspect its structure." : "Choose an imported measure or paste a formula.");
  if (formula.includes("\0")) throw new Error("Remove the null character in the expression.");
  if (bytes(formula) > 24576) throw new Error("The measure exceeds 24 KiB.");
  if (custom && bytes(schema) > 32768) throw new Error("The schema exceeds 32 KiB.");
  if (!$("budget").checkValidity()) throw new Error("Enter a whole number from 1 to 60.");
  const query = {formula,budget:$("budget").valueAsNumber,
    ...(custom ? {schema,generator:$("generator").value} : {task:selected})};
  if (!$("boundLabel").hidden && $("bounded").value) query.bounded = Number($("bounded").value);
  if (bytes(JSON.stringify(query)) > 96 * 1024) throw new Error("The request exceeds 96 KiB.");
  return query;
}

function diagnose() {
  valid = false;
  if (selected === "custom") syncRules();
  controls();
  const id = ++revision;
  clearTimeout(pending);
  $("outcome").hidden = true;
  $("report").removeAttribute("src");
  $("scan").textContent = "Checking…";
  $("conditionPreview").hidden = true;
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
      previewConditions(result);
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

function select(key, template = currentTemplate, fresh = false) {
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
  $("generatorLabel").hidden = !!task;
  $("measurePicker").hidden = !!task || !template.measures?.length;
  $("boundLabel").hidden = !task?.bounded;
  $("bounded").value = "";
  $("measureName").textContent = "";
  $("formula").placeholder = task ? "Paste Measure = … or an expression for "+task.model.measure_table+"…" :
    "Paste Measure = … or a DAX expression…";
  if (task) {
    $("formula").value = drafts.get(key)?.formula || "";
  } else {
    if (fresh) drafts.delete(template.id);
    const draft = drafts.get(template.id) || template;
    $("schema").value = draft.schema;
    $("formula").value = draft.formula;
    $("fileStatus").className = "";
    const count = template.measures?.length || 0;
    $("fileStatus").textContent = template.file ?
      template.file+" · "+(count ? count+" measure"+(count === 1 ? "" : "s") : "Schema imported") :
      "Up to 16 MiB per model or 32 KiB for JSON. Files stay on this computer.";
    $("reset").textContent = template.file ? "Restore import" : "Restore template";
    const warnings = template.warnings || [];
    $("importWarnings").hidden = !warnings.length;
    $("importWarnings").replaceChildren(...warnings.map(note=>text("li",note)));
    $("measures").replaceChildren(new Option("Choose a measure…",""));
    for (const [i,m] of (template.measures || []).entries()) {
      $("measures").add(new Option(m.table+" · "+m.name,String(i)));
      if (m.definition === draft.formula) $("measures").value = String(i);
    }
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
  if (confirm("Restore the original schema and formula? Your edits to this model will be lost.")) {
    select("custom", currentTemplate, true);
  }
}

async function upload() {
  const file = $("upload").files[0];
  $("upload").value = "";
  if (!file || importing || busy) return;
  importing = true;
  controls();
  $("fileStatus").className = "";
  $("fileStatus").textContent = "Reading "+file.name+"…";
  try {
    const format = file.name.toLowerCase().split(".").pop();
    let schema, formula = $("formula").value, measures = [], warnings = [];
    if (format === "json") {
      if (file.size > 32768) throw new Error("The file exceeds 32 KiB.");
      schema = new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
      JSON.parse(schema);
    } else if (format === "pbit" || format === "bim") {
      if (file.size > 16 * 1024 * 1024) throw new Error("The model exceeds 16 MiB.");
      const result = await api("/api/probe/import?format="+format, await file.arrayBuffer());
      schema = formatModel(result.schema);
      measures = result.measures.map(m=>({...m, definition:m.definition || m.name+" = "+m.expression}));
      warnings = result.warnings;
      formula = measures.length === 1 ? measures[0].definition : "";
    } else {
      throw new Error("Choose a .pbit, .bim or schema .json file.");
    }
    if (!imported) {
      const button = text("button","Imported");
      button.type = "button";
      button.dataset.template = "imported";
      button.addEventListener("click",()=>{
        if (currentTemplate !== imported) select("custom",imported);
      });
      $("templates").append(button);
    }
    imported = {id:"imported",schema,formula,measures,warnings,file:file.name};
    select("custom",imported,true);
  } catch (error) {
    $("fileStatus").className = "attention";
    $("fileStatus").textContent = error.message+" The current schema is unchanged.";
  } finally {
    importing = false;
    controls();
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

function showReport(report, archive) {
  $("open").href = report;
  $("html").href = report+"?download=1";
  $("archive").href = archive;
  $("links").hidden = false;
  $("report").src = report;
  $("report").hidden = false;
}

function preview() {
  status("recorded","Support billing · Recorded run",
    "This example uses the bundled measure. Your current edits have not been run. Compare the groups, then expand the 1-minimal certificate.");
  showReport("/api/probe/preview","/api/probe/preview.zip");
  $("outcome").focus();
  $("outcome").scrollIntoView({block:"start"});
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
    const failed = s.status === "runtime_error";
    const title = found ? human(s.axiom)+" violated" : failed ?
      "The measure failed to execute" : "No violation observed";
    const note = [s.steps+" "+(s.steps===1 ? "probe" : "probes")+"."];
    if (found) note.push(s.checks+" single deletions checked.");
    else if (failed) note.push("Check the error cells in the search history.");
    else if (s.quality) note.push("Evidence quality: "+s.quality.level+".",...s.quality.reasons);
    else note.push("A limited search cannot establish correctness.");
    status(found || failed ? "findings" : "observed",title,note.join(" "));
    showReport(state.report,state.archive);
  } catch (error) {
    status("error","Search incomplete",error.message);
  } finally {
    busy = false;
    $("run").textContent = "Run native search";
    controls();
    $("outcome").scrollIntoView({block:"start"});
  }
}

buildRules();
$("task").addEventListener("change",()=>select($("task").value));
$("rules").addEventListener("change",applyRules);
$("matrixRules").addEventListener("change",applyRules);
$("preview").addEventListener("click",preview);
$("measures").addEventListener("change",()=>{
  const i = $("measures").value;
  if (i === "") return;
  $("formula").value = imported.measures[i].definition;
  diagnose();
});
$("formula").addEventListener("input",()=>{ $("measures").value = ""; });
$("reset").addEventListener("click",reset);
$("browse").addEventListener("click",()=>$("upload").click());
$("upload").addEventListener("change",upload);
$("schema").addEventListener("input",()=>{
  $("fileStatus").className = "";
  $("fileStatus").textContent = "Editing model contract · 32 KiB limit.";
  diagnose();
});
for (const id of ["formula","budget","generator","bounded"]) $(id).addEventListener("input",diagnose);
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

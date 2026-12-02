"use strict";

const $ = (id) => document.getElementById(id);
const token = document.querySelector('meta[name="dax-token"]').content;
const fields = {
  Sales: [["LineID","Line ID","id"],["SaleDate","Sale date","date"],["Store","Store","text"],["Revenue","Revenue","integer"],["Cost","Cost","integer"]],
  Orders: [["OrderID","Order ID","id"],["OrderDate","Order date","date"],["OrderAmount","Order amount","integer"]],
  P: [["PaymentID","Payment ID","id"],["OrderID","Order ID","id"],["ReceiptDate","Receipt date","date"],["Amount","Amount received","integer"]],
};
const tableNames = {Sales:"Sales", Orders:"Orders", P:"Receipts"};
const taskNames = {"07":"Weighted gross margin","05":"Receipts by order cohort"};
const contracts = {
  "07":"For the selected month and store, divide total gross profit by total revenue. Return BLANK when revenue is zero or no sales are visible.",
  "05":"Select orders by order month. Sum all receipts for those orders through the end of the ledger, including later payments. An empty set is zero.",
};
const kinds = {unanswered:"Unanswered",number:"Number",blank:"BLANK",insufficient:"Insufficient information"};
const defaults = {kind:"unanswered",value:null,reason:""};
const state = {task:"07", step:"facts", workspaces:{}, enabled:false, busy:false};
const storageKey = "dax-ledgers-v1";
const workspace = () => state.workspaces[state.task];
const draft = () => workspace().draft;
const currentLock = (w) => w?.lock?.history.at(-1);
const isLocked = (w) => Boolean(w && !w.dirty && currentLock(w));
const copy = (obj) => JSON.parse(JSON.stringify(obj));

function node(tag, content, className) {
  const item = document.createElement(tag);
  if (content !== undefined) item.textContent = content;
  if (className) item.className = className;
  return item;
}
function button(text, className, click) {
  const item = node("button",text,className);
  item.type = "button";
  item.addEventListener("click",click);
  return item;
}
function option(value, label) {
  const item = node("option",label);
  item.value = value;
  return item;
}
function selectNode(values, selected) {
  const item = node("select");
  for (const [code,label] of Object.entries(values)) item.append(option(code,label));
  item.value = selected;
  return item;
}
function notice(message="", error=false) {
  $("notice").textContent = message;
  $("notice").dataset.error = String(error);
  $("notice").hidden = !message;
}
function save() {
  const data = {};
  for (const [key, w] of Object.entries(state.workspaces)) {
    data[key] = {draft:w.draft, lock:w.lock, dirty:w.dirty, job:w.job, matrixJob:w.matrixJob,
      matrixSource:w.matrixSource, matrixFormula:w.matrixFormula};
  }
  try {
    sessionStorage.setItem(storageKey, JSON.stringify({task:state.task,step:state.step,data}));
    $("autosave").textContent = "This tab keeps a local draft. Export JSON to keep a copy.";
  } catch (_) {
    $("autosave").textContent = "Browser storage is unavailable. Export the ledger as JSON to keep a copy.";
  }
}
async function api(url, payload, rawBody) {
  const init = {cache:"no-store"};
  if (payload !== undefined || rawBody !== undefined) {
    init.method = "POST";
    init.headers = {"Content-Type":"application/json","X-DAX-Token":token};
    init.body = rawBody ?? JSON.stringify(payload);
  }
  const response = await fetch(url,init);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The local server could not process the request.");
  return data;
}
function emptyWork(value) {
  return {draft:value,lock:null,dirty:false,job:null,result:null,
    matrixSource:"qwen",matrixFormula:"",matrixJob:null,matrixResult:null};
}
function availability() {
  $("editor").inert = !workspace() || state.busy;
  for (const b of document.querySelectorAll(".ledger-rail button,.steps button")) b.disabled = state.busy || !workspace();
}
async function action(run) {
  if (state.busy) return;
  state.busy = true;
  availability();
  try { await run(); }
  catch (err) {notice(err.message,true);}
  finally {state.busy = false;availability();}
}
function changed() {
  const w = workspace();
  w.dirty = true;
  w.job = null;
  w.result = null;
  w.matrixJob = null;
  w.matrixResult = null;
  notice();
  updateStatus();
  save();
}
function setStep(step) {
  state.step = step;
  for (const b of document.querySelectorAll(".steps button")) {
    if (b.dataset.step === step) b.setAttribute("aria-current","step");
    else b.removeAttribute("aria-current");
    $(b.dataset.step).hidden = b.dataset.step !== step;
  }
  save();
}
function go(step) {
  setStep(step);
  const heading = $(step).querySelector("h2,label");
  if (heading) {heading.tabIndex=-1;heading.focus({preventScroll:true});}
  document.querySelector(".steps").scrollIntoView({block:"nearest"});
}
function download(name, value) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value,null,2)+"\n"],{type:"application/json;charset=utf-8"}));
  const link = node("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function numberOrNull(input) {
  if (!input.value || !Number.isFinite(input.valueAsNumber)) return null;
  return input.valueAsNumber;
}
function labelFor(title, input) {
  const label = node("label",title);
  label.append(input);
  return label;
}
function fillTable(table) {
  const rows = draft().tables[table];
  const section = node("section");
  const head = node("div",undefined,"section-head");
  const title = node("h2",tableNames[table],"table-name");
  title.append(node("code",table));
  const add = button(table==="P"?"Add receipt":table==="Orders"?"Add order":"Add sale","secondary",()=>{
    const row = {};
    for (const [col,,type] of fields[table]) row[col] = type === "text" || type === "date" ? "" : null;
    const first = fields[table][0][0];
    row[first] = Math.max(0,...rows.map(r=>Number(r[first]) || 0))+1;
    rows.push(row);
    changed(); renderTables();
    $(table+"-"+(rows.length-1)+"-"+fields[table][1][0]).focus();
  });
  add.disabled = rows.length >= 200;
  head.append(title,add);section.append(head);
  const grid = node("table",undefined,"fact");
  grid.setAttribute("aria-label",tableNames[table]);
  const header=node("tr");
  for (const [col,columnLabel] of fields[table]) {
    const th=node("th",columnLabel);th.scope="col";th.append(node("small",col));header.append(th);
  }
  const last=node("th","Actions","delete-col");last.scope="col";header.append(last);
  const thead=node("thead");thead.append(header);grid.append(thead);
  const body=node("tbody");
  if (!rows.length) {
    const line=node("tr"), cell=node("td","No rows yet.","empty");
    cell.colSpan=fields[table].length+1;line.append(cell);body.append(line);
  }
  rows.forEach((record,index)=>{
    const line=node("tr");
    for (const [col,columnLabel,type] of fields[table]) {
      const cell=node("td");cell.dataset.label=columnLabel;
      const input=node("input");
      input.id=table+"-"+index+"-"+col;
      input.setAttribute("aria-label",tableNames[table]+" row "+(index+1)+", "+columnLabel);
      input.type=type==="date"?"date":type==="text"?"text":"number";
      if (input.type==="number") {input.step="1";input.min=type==="id"?"1":"";}
      input.value=record[col] ?? "";
      input.addEventListener("input",()=>{
        record[col]=input.type==="number"?numberOrNull(input):input.value;
        changed();
      });
      cell.append(input);line.append(cell);
    }
    const cell=node("td");
    const remove=button("Delete","remove",()=>{
      rows.splice(index,1);changed();renderTables();
      const next=$(table+"-"+Math.min(index,rows.length-1)+"-"+fields[table][0][0]);
      (next || document.querySelector('[data-table="'+table+'"] button')).focus();
    });
    remove.setAttribute("aria-label","Delete "+tableNames[table]+" row "+(index+1));
    cell.append(remove);line.append(cell);body.append(line);
  });
  grid.append(body);section.append(grid);section.dataset.table=table;
  return section;
}
function renderTables() {
  $("tables").replaceChildren(...Object.keys(draft().tables).map(fillTable));
}
function scopeCard(scope,index) {
  const card=node("article",undefined,"scope"), head=node("div",undefined,"section-head");
  const title=node("h3","Filter context "+(index+1)), remove=button("Remove filter context","remove",()=>{
    draft().scopes.splice(index,1);changed();renderScopes();
    $("add-scope").focus();
  });
  remove.disabled=draft().scopes.length<=1;
  head.append(title,remove);card.append(head);
  const grid=node("div",undefined,"scope-grid");
  const month=node("input");month.type="month";month.value=scope.month;
  month.addEventListener("input",()=>{scope.month=month.value;changed();});
  grid.append(labelFor("Month",month));
  if (state.task==="07") {
    const store=node("input");store.value=scope.store ?? "";store.placeholder="All stores";
    store.addEventListener("input",()=>{scope.store=store.value || null;changed();});
    grid.append(labelFor("Store (optional)",store));
  }
  const kind=selectNode(kinds,scope.expect.kind);
  kind.addEventListener("change",()=>{
    scope.expect.kind=kind.value;
    if (kind.value!=="number") scope.expect.value=null;
    changed();renderScopes();
    const updated=$("scopes").children[index];
    updated.querySelector(kind.value==="number"?"[data-value]":"select").focus();
  });
  grid.append(labelFor("Expected result",kind));
  if (scope.expect.kind==="number") {
    const value=node("input");value.type="number";value.step="any";value.dataset.value="true";
    value.value=scope.expect.value ?? "";
    value.addEventListener("input",()=>{scope.expect.value=numberOrNull(value);changed();});
    grid.append(labelFor(state.task==="07"?"Gross margin as a decimal":"Expected receipts",value));
  }
  card.append(grid);
  if(state.task==="07" && scope.expect.kind==="number") card.append(node("p","Enter percentages as decimals, for example 0.2 for 20%.","hint"));
  const reason=node("textarea");reason.rows=2;reason.value=scope.expect.reason;
  reason.addEventListener("input",()=>{scope.expect.reason=reason.value;changed();});
  const reasonLabel=labelFor(scope.expect.kind==="insufficient"?"What business information is missing?":"Calculation notes (optional)",reason);
  reasonLabel.className="field";
  card.append(reasonLabel);return card;
}
function renderScopes() {
  $("scopes").replaceChildren(...draft().scopes.map(scopeCard));
  $("add-scope").disabled=draft().scopes.length>=32;
}
function resultLink(url,title,filename) {
  const a=node("a",title);a.href=url;
  if(filename) a.download=filename;
  else {a.target="_blank";a.rel="noopener";}
  return a;
}
function updateMatrix(w, locked, ledgerPending) {
  $("matrix-panel").hidden=w.draft.task!=="07";
  $("matrix-shortcut").hidden=$("matrix-panel").hidden;
  if($("matrix-panel").hidden) return;
  const pending=Boolean(w.matrixJob && !w.matrixResult);
  const custom=w.matrixSource==="custom";
  $("matrix-custom").hidden=!custom;
  $("matrix-source").disabled=pending;
  $("matrix-formula").disabled=pending;
  $("matrix-run").disabled=!state.enabled||!locked||pending||ledgerPending||(custom&&!w.matrixFormula.trim());
  $("matrix-run").textContent=pending?"Running matrix audit…":w.matrixResult?"Run matrix audit again":"Run matrix audit";
  $("matrix-info").textContent=!state.enabled?"The archived example opens locally. New native runs require Windows and Power BI Desktop.":
    !locked?"Lock this revision to check the measure with both date axes.":
    pending?"Running the grouped matrix and scalar queries.":
    w.matrixResult?"Matrix audit complete for revision v"+w.matrixResult.version+".":
    "Using locked revision v"+w.lock.history.length+".";
  const result=$("matrix-results");result.replaceChildren();result.hidden=!locked||!w.matrixResult;
  if(!result.hidden) {
    const v=w.matrixResult;
    result.append(resultLink(v.report,"Open matrix report ↗"),resultLink(v.report+"?download=1","Download offline HTML","matrix-report.html"),
      resultLink(v.archive,"Download replay archive","matrix-archive.zip"),
      node("small","The archive includes all locked revisions, author details, source and expected values.","archive-contents"));
  }
}
function updateStatus() {
  const w=workspace();
  if (!w) return;
  const saved=currentLock(w), locked=isLocked(w);
  const version=w.lock?.history.length||0;
  $("stage-label").textContent=locked?"Locked · v"+version:saved?"Revised draft":"Draft";
  $("stage-label").dataset.locked=String(locked);
  $("rows-count").textContent=Object.values(w.draft.tables).reduce((sum,rows)=>sum+rows.length,0);
  $("scope-count").textContent=w.draft.scopes.length;
  $("answered-count").textContent=w.draft.scopes.filter(s=>s.expect.kind!=="unanswered").length;
  $("lock").textContent=locked?"Revision locked":saved?"Lock as v"+(version+1):"Lock revision";
  $("lock").disabled=locked;
  $("download-lock").hidden=!saved;
  $("download-lock").textContent=locked?"Download locked ledger":"Download last locked revision";
  $("history").hidden=!saved;
  if(saved) {
    $("history-list").replaceChildren(...w.lock.history.map((item,i)=>node("li","v"+(i+1)+" · "+item.digest)));
  }
  const pending=Boolean(w.job && !w.result);
  $("reveal").disabled=!locked||!state.enabled||pending||Boolean(w.matrixJob&&!w.matrixResult);
  $("reveal").textContent=pending?"Running native checks…":w.result?"Run checks again":"Run and view results";
  $("review-info").textContent=!state.enabled?"You can create and lock a ledger on this platform. Native checks require Windows and Power BI Desktop.":
    !locked?"Lock the ledger to run the reference measure and archived model responses.":
    pending?"The engine is checking this revision. The cell-level report will appear here.":
    w.result?"Results for locked revision v"+version+".":"Expected values saved. Run the check to compare the business calculation with the model results.";
  const result=$("results");result.replaceChildren();result.hidden=!locked||!w.result;
  if(!result.hidden){
    const v=w.result;
    result.append(resultLink(v.report,"Open cell-level report ↗"),resultLink(v.report,"Download offline report","ledger-report.html"),
      resultLink(v.data,"Download evaluation JSON","evaluation.json"),resultLink(v.record,"Download native results","recording.json"));
  }
  updateMatrix(w,locked,pending);
}
function render() {
  const value=draft();
  $("heading").textContent=taskNames[state.task];
  $("crumb").textContent="Ledger workbench / Task "+state.task;
  $("contract").textContent=contracts[state.task];
  $("title").value=value.title;
  $("author-name").value=value.author.name;
  $("origin").value=value.author.origin;
  $("seen").value=value.author.seen;
  $("share").checked=value.author.share;
  $("matrix-source").value=workspace().matrixSource;
  $("matrix-formula").value=workspace().matrixFormula;
  for(const b of document.querySelectorAll(".task")) b.setAttribute("aria-current",String(b.dataset.task===state.task));
  renderTables();renderScopes();updateStatus();setStep(state.step);
}
async function loadTask(task, step) {
  if(!state.workspaces[task]) state.workspaces[task]=emptyWork(await api("/api/ledger/template?task="+task));
  state.task=task;state.step=step;notice();render();
}
function downloadLock() {
  const w=workspace();download("ledger-"+state.task+"-v"+w.lock.history.length+"-locked.json",w.lock);
}
async function poll(w, job, matrix=false) {
  const jobKey=matrix?"matrixJob":"job", resultKey=matrix?"matrixResult":"result";
  try {
    while(w[jobKey]===job){
      const result=await api("/api/jobs/"+job.id);
      if(w[jobKey]!==job) return;
      if(result.status==="running"){
        await new Promise(r=>setTimeout(r,850));continue;
      }
      if(result.status!=="reviewed") throw new Error(result.message||"The check did not produce a report.");
      if(matrix && (result.action!=="matrix" || result.digest!==currentLock(w)?.digest || result.digest!==job.digest)){
        throw new Error("These results belong to another revision. Run the matrix audit again.");
      }
      w[resultKey]=result;
      if(workspace()===w){updateStatus();notice(matrix?"Matrix audit complete. Open the report for individual rows and totals.":"Check complete. Open the report to inspect the transactions in each filter context.");}
      return;
    }
  }catch(err){
    if(w[jobKey]!==job) return;
    w[jobKey]=null;w[resultKey]=null;save();
    if(workspace()===w){updateStatus();notice(err.message,true);}
  }
}
async function importLedger(file) {
  if(!file) return;
  if(file.size>32*1024*1024) throw new Error("The ledger exceeds the 32 MiB file limit.");
  const source=await file.text();
  let value;
  try {value=JSON.parse(source);} catch(_){throw new Error("The file is not valid JSON.");}
  // Drop indentation without reparsing keys; duplicate fields must still reach the validator.
  const compact=source.replace(/("(?:[^"\\]|\\.)*")|[ \t\r\n]+/g, (match,quoted)=>quoted ?? "");
  let incoming;
  if(value?.format==="dax-ledger-lock/1"){
    const {draft:verified}=await api("/api/ledger/inspect",undefined,'{"envelope":'+compact+'}');
    incoming=emptyWork(verified);incoming.lock=value;
  } else if(value?.format==="dax-ledger/1") {
    const {draft:verified}=await api("/api/ledger/validate",undefined,'{"draft":'+compact+'}');
    incoming=emptyWork(verified);incoming.dirty=true;
  } else throw new Error("Select an exported ledger draft or a locked ledger.");
  const target=state.workspaces[incoming.draft.task];
  if((target?.dirty||target?.lock) && !confirm("Replace this task's ledger in the current tab with the imported file?")) return;
  state.task=incoming.draft.task;state.step=incoming.lock?"review":"facts";state.workspaces[state.task]=incoming;
  render();notice(incoming.lock?"Revision digests verified. The locked ledger is ready to check.":"Draft imported.");
}

for(const b of document.querySelectorAll(".task")) b.addEventListener("click",()=>action(()=>loadTask(b.dataset.task,"facts")));
for(const b of document.querySelectorAll(".steps button,[data-go]")) b.addEventListener("click",()=>go(b.dataset.step||b.dataset.go));
for(const [id,key] of [["author-name","name"],["origin","origin"],["seen","seen"],["share","share"]]){
  $(id).addEventListener(id==="author-name"?"input":"change",()=>{draft().author[key]=id==="share"?$(id).checked:$(id).value;changed();});
}
$("title").addEventListener("input",()=>{draft().title=$("title").value;changed();});
$("add-scope").addEventListener("click",()=>{
  const scopes=draft().scopes;
  let n=scopes.length+1;while(scopes.some(s=>s.id==="scope-"+n)) n++;
  scopes.push({id:"scope-"+n,month:scopes.at(-1)?.month||"2025-05",store:null,expect:{...defaults}});
  changed();renderScopes();$("scopes").lastElementChild.querySelector("input").focus();
});
$("import").addEventListener("click",()=>$("file").click());
$("file").addEventListener("change",()=>{const [file]=$("file").files;$("file").value="";action(()=>importLedger(file));});
$("new").addEventListener("click",()=>action(async()=>{
  const w=workspace();
  if((w.dirty||w.lock)&&!confirm("Replace this task's ledger in the current tab with an empty ledger?")) return;
  const template=await api("/api/ledger/template?task="+state.task);
  state.workspaces[state.task]=emptyWork(template);state.step="facts";render();notice("New ledger created.");
}));
$("export").addEventListener("click",()=>action(async()=>{
  const {draft:value}=await api("/api/ledger/validate",{draft:draft()});
  download("ledger-"+state.task+"-draft.json",value);notice("Draft exported.");
}));
$("download-lock").addEventListener("click",downloadLock);
$("lock").addEventListener("click",()=>action(async()=>{
  const w=workspace();
  const envelope=await api("/api/ledger/lock",{draft:w.draft,previous:w.lock});
  w.lock=envelope;w.draft=copy(currentLock(w).draft);w.dirty=false;w.job=null;w.result=null;
  w.matrixJob=null;w.matrixResult=null;
  render();notice("Revision v"+envelope.history.length+" is locked. Download it or run native checks.");
}));
$("reveal").addEventListener("click",()=>action(async()=>{
  const w=workspace();if(!isLocked(w)) return;
  const result=await api("/api/ledger/review",{envelope:w.lock});
  const job={id:result.id,session:token};w.job=job;w.result=null;save();notice();updateStatus();void poll(w,job);
}));
function setMatrixSource() {
  const w=workspace();
  w.matrixSource=$("matrix-source").value;w.matrixFormula=$("matrix-formula").value;
  w.matrixJob=null;w.matrixResult=null;
  updateStatus();save();notice();
}
$("matrix-source").addEventListener("change",setMatrixSource);
$("matrix-formula").addEventListener("input",setMatrixSource);
$("matrix-go").addEventListener("click",()=>{
  setStep("review");$("matrix-title").focus();
});
$("matrix-run").addEventListener("click",()=>action(async()=>{
  const w=workspace();if(!isLocked(w)||w.draft.task!=="07") return;
  const source=w.matrixSource==="custom"?{formula:w.matrixFormula}:{model:w.matrixSource};
  const digest=currentLock(w).digest;
  const result=await api("/api/ledger/matrix",{envelope:w.lock,...source});
  const job={id:result.id,session:token,digest};w.matrixJob=job;w.matrixResult=null;
  save();notice();updateStatus();void poll(w,job,true);
}));
async function init(){
  const catalog=await api("/api/catalog");state.enabled=catalog.enabled;
  let saved;
  try{saved=JSON.parse(sessionStorage.getItem(storageKey)||"null");}catch(_){}
  if(saved?.data && taskNames[saved.task]){
    for(const key of Object.keys(taskNames)){
      const previous=saved.data[key];
      if(previous?.draft?.format==="dax-ledger/1" && previous.draft.task===key){
        state.workspaces[key]={...emptyWork(previous.draft),...previous,result:null,matrixResult:null};
        if(previous.job?.session!==token) state.workspaces[key].job=null;
        if(previous.matrixJob?.session!==token || previous.matrixJob?.digest!==currentLock(previous)?.digest || previous.dirty) {
          state.workspaces[key].matrixJob=null;
        }
      }
    }
    await loadTask(saved.task,["facts","expect","review"].includes(saved.step)?saved.step:"facts");
  } else await loadTask("07","facts");
  availability();
  for(const w of Object.values(state.workspaces)) {
    if(w.job) void poll(w,w.job);
    if(w.matrixJob) void poll(w,w.matrixJob,true);
  }
}
init().catch(err=>notice(err.message,true));

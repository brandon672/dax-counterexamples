"use strict";

const $ = (id) => document.getElementById(id);
const token = document.querySelector('meta[name="dax-token"]').content;
const fields = {
  Sales: [["LineID","明细编号","id"],["SaleDate","销售日期","date"],["Store","门店","text"],["Revenue","收入","integer"],["Cost","成本","integer"]],
  Orders: [["OrderID","订单编号","id"],["OrderDate","下单日期","date"],["OrderAmount","订单金额","integer"]],
  P: [["PaymentID","回款编号","id"],["OrderID","关联订单","id"],["ReceiptDate","到账日期","date"],["Amount","回款金额","integer"]],
};
const tableNames = {Sales:"销售明细", Orders:"订单", P:"到账回款"};
const taskNames = {"07":"合计加权毛利率","05":"订单批次回款"};
const contracts = {
  "07":"按所选月份和门店，用总收入减总成本的差额除以总收入。分母为零或没有明细时，业务口径要求留空。",
  "05":"按下单月份选出一批订单，累计它们截至账本末日的全部回款，包括所选月份之后到账的款项。空集按 0 计。",
};
const kinds = {unanswered:"尚未填写",number:"数值",blank:"明确期望空白（BLANK）",insufficient:"信息不足"};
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
    $("autosave").textContent = "本标签页会暂存填写内容。离开前可导出 JSON。";
  } catch (_) {
    $("autosave").textContent = "当前浏览器无法暂存这份账本，请导出 JSON 留存。";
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
  if (!response.ok) throw new Error(data.error || "本机服务无法处理请求。");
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
  const add = button("＋ 添加"+(table==="P"?"回款":table==="Orders"?"订单":"明细"),"secondary",()=>{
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
  for (const [col,zh] of fields[table]) {
    const th=node("th",zh);th.scope="col";th.append(node("small",col));header.append(th);
  }
  const last=node("th","操作","delete-col");last.scope="col";header.append(last);
  const thead=node("thead");thead.append(header);grid.append(thead);
  const body=node("tbody");
  if (!rows.length) {
    const line=node("tr"), cell=node("td","还没有"+tableNames[table]+"记录。","empty");
    cell.colSpan=fields[table].length+1;line.append(cell);body.append(line);
  }
  rows.forEach((record,index)=>{
    const line=node("tr");
    for (const [col,zh,type] of fields[table]) {
      const cell=node("td");cell.dataset.label=zh;
      const input=node("input");
      input.id=table+"-"+index+"-"+col;
      input.setAttribute("aria-label",tableNames[table]+"第 "+(index+1)+" 行"+zh);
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
    const remove=button("删除","remove",()=>{
      rows.splice(index,1);changed();renderTables();
      const next=$(table+"-"+Math.min(index,rows.length-1)+"-"+fields[table][0][0]);
      (next || document.querySelector('[data-table="'+table+'"] button')).focus();
    });
    remove.setAttribute("aria-label","删除"+tableNames[table]+"第 "+(index+1)+" 行");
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
  const title=node("h3","筛选 "+(index+1)), remove=button("删除筛选","remove",()=>{
    draft().scopes.splice(index,1);changed();renderScopes();
    $("add-scope").focus();
  });
  remove.disabled=draft().scopes.length<=1;
  head.append(title,remove);card.append(head);
  const grid=node("div",undefined,"scope-grid");
  const month=node("input");month.type="month";month.value=scope.month;
  month.addEventListener("input",()=>{scope.month=month.value;changed();});
  grid.append(labelFor("月份",month));
  if (state.task==="07") {
    const store=node("input");store.value=scope.store ?? "";store.placeholder="全部门店";
    store.addEventListener("input",()=>{scope.store=store.value || null;changed();});
    grid.append(labelFor("门店（可留空）",store));
  }
  const kind=selectNode(kinds,scope.expect.kind);
  kind.addEventListener("change",()=>{
    scope.expect.kind=kind.value;
    if (kind.value!=="number") scope.expect.value=null;
    changed();renderScopes();
    const updated=$("scopes").children[index];
    updated.querySelector(kind.value==="number"?"[data-value]":"select").focus();
  });
  grid.append(labelFor("预期类型",kind));
  if (scope.expect.kind==="number") {
    const value=node("input");value.type="number";value.step="any";value.dataset.value="true";
    value.value=scope.expect.value ?? "";
    value.addEventListener("input",()=>{scope.expect.value=numberOrNull(value);changed();});
    grid.append(labelFor(state.task==="07"?"毛利率（小数）":"预计回款金额",value));
  }
  card.append(grid);
  if(state.task==="07" && scope.expect.kind==="number") card.append(node("p","按小数填写。例如 20% 填 0.2。","hint"));
  const reason=node("textarea");reason.rows=2;reason.value=scope.expect.reason;
  reason.addEventListener("input",()=>{scope.expect.reason=reason.value;changed();});
  const reasonLabel=labelFor(scope.expect.kind==="insufficient"?"缺少哪些业务信息？":"手算理由（选填）",reason);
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
  $("matrix-run").textContent=pending?"正在执行矩阵复核…":w.matrixResult?"重新运行矩阵复核":"运行矩阵复核";
  $("matrix-info").textContent=!state.enabled?"本机可以查看归档示例。运行新复核需要 Windows 和 Power BI Desktop。":
    !locked?"锁定当前版本后，即可在两种日期轴上运行所选公式。":
    pending?"正在执行分组查询与独立查询。":
    w.matrixResult?"已完成锁定版本 v"+w.matrixResult.version+" 的矩阵复核。":
    "将使用锁定版本 v"+w.lock.history.length+" 的账本。";
  const result=$("matrix-results");result.replaceChildren();result.hidden=!locked||!w.matrixResult;
  if(!result.hidden) {
    const v=w.matrixResult;
    result.append(resultLink(v.report,"打开交互矩阵报告 ↗"),resultLink(v.report+"?download=1","下载离线 HTML","matrix-report.html"),
      resultLink(v.archive,"下载完整回放归档","matrix-archive.zip"),
      node("small","回放归档保留每版锁定记录，包括署名、来源和手算预期。","archive-contents"));
  }
}
function updateStatus() {
  const w=workspace();
  if (!w) return;
  const saved=currentLock(w), locked=isLocked(w);
  const version=w.lock?.history.length||0;
  $("stage-label").textContent=locked?"已锁定 · v"+version:saved?"修订草稿":"草稿";
  $("stage-label").dataset.locked=String(locked);
  $("rows-count").textContent=Object.values(w.draft.tables).reduce((sum,rows)=>sum+rows.length,0);
  $("scope-count").textContent=w.draft.scopes.length;
  $("answered-count").textContent=w.draft.scopes.filter(s=>s.expect.kind!=="unanswered").length;
  $("lock").textContent=locked?"当前版本已锁定":saved?"锁定为 v"+(version+1):"锁定当前版本";
  $("lock").disabled=locked;
  $("download-lock").hidden=!saved;
  $("download-lock").textContent=locked?"下载锁定记录":"下载上次锁定版本";
  $("history").hidden=!saved;
  if(saved) {
    $("history-list").replaceChildren(...w.lock.history.map((item,i)=>node("li","v"+(i+1)+" · "+item.digest)));
  }
  const pending=Boolean(w.job && !w.result);
  $("reveal").disabled=!locked||!state.enabled||pending||Boolean(w.matrixJob&&!w.matrixResult);
  $("reveal").textContent=pending?"正在执行原生复核…":w.result?"重新运行复核":"运行并揭示结果";
  $("review-info").textContent=!state.enabled?"当前环境可填写、锁定和下载账本。原生复核需要在安装 Power BI Desktop 的 Windows 上运行。":
    !locked?"锁定当前账本后，可以执行参考 DAX 和归档的模型公式。":
    pending?"引擎正在核对当前锁定版本；完成后可打开或下载逐格报告。":
    w.result?"本次结果属于锁定版本 v"+version+"。":"预期已保存。运行后将显示业务参考和模型结果。";
  const result=$("results");result.replaceChildren();result.hidden=!locked||!w.result;
  if(!result.hidden){
    const v=w.result;
    result.append(resultLink(v.report,"打开逐格报告 ↗"),resultLink(v.report,"下载离线报告","ledger-report.html"),
      resultLink(v.data,"下载复核数据","evaluation.json"),resultLink(v.record,"下载原生记录","recording.json"));
  }
  updateMatrix(w,locked,pending);
}
function render() {
  const value=draft();
  $("heading").textContent=taskNames[state.task];
  $("crumb").textContent="自带账本复核　/　题 "+state.task;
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
      if(result.status!=="reviewed") throw new Error(result.message||"复核未能生成报告。");
      if(matrix && (result.action!=="matrix" || result.digest!==currentLock(w)?.digest || result.digest!==job.digest)){
        throw new Error("结果与当前锁定版本不一致，请重新运行矩阵复核。");
      }
      w[resultKey]=result;
      if(workspace()===w){updateStatus();notice(matrix?"矩阵复核完成，可打开报告查看单元格与总计。":"复核完成。可以查看每个筛选的交易和判断依据。");}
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
  if(file.size>32*1024*1024) throw new Error("账本文件超过 32 MiB，请检查选择的文件。");
  const source=await file.text();
  let value;
  try {value=JSON.parse(source);} catch(_){throw new Error("文件不是有效的 JSON。");}
  // Drop indentation without reparsing keys; duplicate fields must still reach the validator.
  const compact=source.replace(/("(?:[^"\\]|\\.)*")|[ \t\r\n]+/g, (match,quoted)=>quoted ?? "");
  let incoming;
  if(value?.format==="dax-ledger-lock/1"){
    const {draft:verified}=await api("/api/ledger/inspect",undefined,'{"envelope":'+compact+'}');
    incoming=emptyWork(verified);incoming.lock=value;
  } else if(value?.format==="dax-ledger/1") {
    const {draft:verified}=await api("/api/ledger/validate",undefined,'{"draft":'+compact+'}');
    incoming=emptyWork(verified);incoming.dirty=true;
  } else throw new Error("请选择本工具导出的草稿或锁定记录。");
  const target=state.workspaces[incoming.draft.task];
  if((target?.dirty||target?.lock) && !confirm("导入将替换标签页内这道题的账本。继续吗？")) return;
  state.task=incoming.draft.task;state.step=incoming.lock?"review":"facts";state.workspaces[state.task]=incoming;
  render();notice(incoming.lock?"已核对全部修订摘要，可以复核这份锁定账本。":"已导入草稿。");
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
  if((w.dirty||w.lock)&&!confirm("新建会清空标签页内这道题的账本。继续吗？")) return;
  const template=await api("/api/ledger/template?task="+state.task);
  state.workspaces[state.task]=emptyWork(template);state.step="facts";render();notice("已新建空白账本。");
}));
$("export").addEventListener("click",()=>action(async()=>{
  const {draft:value}=await api("/api/ledger/validate",{draft:draft()});
  download("ledger-"+state.task+"-draft.json",value);notice("已导出草稿。");
}));
$("download-lock").addEventListener("click",downloadLock);
$("lock").addEventListener("click",()=>action(async()=>{
  const w=workspace();
  const envelope=await api("/api/ledger/lock",{draft:w.draft,previous:w.lock});
  w.lock=envelope;w.draft=copy(currentLock(w).draft);w.dirty=false;w.job=null;w.result=null;
  w.matrixJob=null;w.matrixResult=null;
  render();notice("已锁定 v"+envelope.history.length+"。可下载保存，或运行原生复核。");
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

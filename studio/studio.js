"use strict";
const $ = (id) => document.getElementById(id);
const token = document.querySelector('meta[name="dax-token"]').content;
const jobsKey = "daxlab-jobs-"+token.slice(0,12);
const state = {tasks:[], selected:"", enabled:false, drafts:{}, jobs:{}, results:{}, busy:true};

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function api(url, options={}) {
  const response = await fetch(url, {cache:"no-store", ...options});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "本地服务请求失败。");
  return data;
}

function remember() {
  try {
    sessionStorage.setItem("daxlab-drafts",JSON.stringify(state.drafts));
    sessionStorage.setItem(jobsKey,JSON.stringify(state.jobs));
    sessionStorage.setItem("daxlab-selected",state.selected);
  }
  catch (_) { /* 禁用浏览器存储时，当前页仍可使用。 */ }
}

function renderResult() {
  const data = state.results[state.selected];
  const labels = {
    running:["…","验证中","正在本机执行 DAX，完成后这里会显示结果。"],
    passed:["✓","验证通过","此公式通过了本题的全部账本与筛选检查。"],
    findings:["!","发现问题","打开报告可查看公式错误，或定位数值有差异的账本和筛选条件。"],
    error:["!","验证未完成",""],
    idle:["·","等待验证",state.enabled ? "粘贴公式后可检查基准、开发和留出账本。" : "此平台支持浏览题库与示例报告。原生执行需要 Windows 和 Power BI Desktop。"]
  };
  const status = data?.status || "idle";
  const [icon,title,body] = labels[status];
  $("result").dataset.status = status;
  $("resultIcon").textContent = icon;
  $("resultTitle").textContent = title;
  $("resultText").textContent = data?.message || body;
  const links = $("resultLinks");
  links.replaceChildren();
  if (data?.report) {
    const report = element("a","打开本次报告 ↗");
    report.href = data.report;
    report.target = "_blank";
    report.rel = "noopener";
    const raw = element("a","下载 JSON");
    raw.href = data.data;
    raw.download = "evaluation.json";
    links.append(report,raw);
  }
  $("formula").readOnly = status === "running";
  $("run").disabled = !state.enabled || state.busy || !$("formula").value.trim();
}

function updateLines() {
  const count = $("formula").value.split("\n").length;
  $("lines").textContent = Array.from({length:count},(_,i)=>String(i+1)).join("\n");
  $("lines").scrollTop = $("formula").scrollTop;
}

function selectTask(id) {
  const task = state.tasks.find((item)=>item.id===id);
  if (!task) return;
  state.selected = id;
  $("mobileSelect").value = id;
  for (const button of document.querySelectorAll(".nav-btn")) button.setAttribute("aria-current",String(button.dataset.id===id));
  $("crumb").textContent = task.family + "  /  " + task.id;
  $("taskTitle").textContent = task.title;
  const prompt = $("prompt");
  prompt.replaceChildren();
  const localPrompt = task.prompt.split("\n").slice(1).join("\n") || task.prompt;
  for (const [index,part] of localPrompt.split("`").entries())
    prompt.append(index%2 ? element("code",part) : document.createTextNode(part));
  const body = $("schemaBody");
  body.replaceChildren();
  for (const [table,cols] of Object.entries(task.schema)) {
    const row = element("div",undefined,"table-def");
    row.append(element("span",table,"table-name"));
    for (const [name,type] of Object.entries(cols))
      row.append(element("span",name+" · "+type,"schema-chip"));
    body.append(row);
  }
  for (const r of task.relationships)
    body.append(element("p",r.toTable+"["+r.toColumn+"] → "+r.fromTable+"["+r.fromColumn+"] · "+(r.active?"活动关系":"非活动关系"),"rel"));
  $("formula").value = state.drafts[id] || "";
  updateLines();
  renderResult();
  remember();
}

function renderNavigation() {
  const families = [...new Set(state.tasks.map((t)=>t.family))];
  for (const family of families) {
    const group = element("section",undefined,"family");
    group.append(element("h3",family));
    const optgroup = element("optgroup");
    optgroup.label = family;
    for (const task of state.tasks.filter((t)=>t.family===family)) {
      const btn = element("button",undefined,"nav-btn");
      btn.type = "button";
      btn.dataset.id = task.id;
      btn.append(element("small",task.id),element("span",task.title));
      btn.addEventListener("click",()=>selectTask(task.id));
      group.append(btn);
      const option = element("option",task.id+" · "+task.title);
      option.value = task.id;
      optgroup.append(option);
    }
    $("taskNav").append(group);
    $("mobileSelect").append(optgroup);
  }
  $("taskCount").textContent = String(state.tasks.length);
}

async function follow(task, id) {
  while (true) {
    const status = await api("/api/jobs/"+id);
    if (state.jobs[task] !== id) return;
    state.results[task] = status;
    renderResult();
    if (status.status !== "running") return;
    await new Promise((done)=>setTimeout(done,750));
  }
}

async function evaluate() {
  if ($("run").disabled) return;
  const task = state.selected;
  const formula = $("formula").value;
  state.busy = true;
  state.results[task] = {status:"running"};
  renderResult();
  try {
    const job = await api("/api/jobs",{method:"POST",headers:{"Content-Type":"application/json","X-DAX-Token":token},
                                       body:JSON.stringify({task,formula})});
    state.jobs[task] = job.id;
    remember();
    await follow(task,job.id);
  } catch (error) {state.results[task] = {status:"error",message:error.message};}
  finally {state.busy = false;renderResult();}
}

$("mobileSelect").addEventListener("change",(event)=>selectTask(event.target.value));
$("formula").addEventListener("input",()=>{
  state.drafts[state.selected] = $("formula").value;
  if (state.results[state.selected]?.status !== "running") {
    delete state.results[state.selected];
    delete state.jobs[state.selected];
  }
  updateLines();remember();renderResult();
});
$("formula").addEventListener("scroll",()=>$("lines").scrollTop=$("formula").scrollTop);
$("formula").addEventListener("keydown",(event)=>{
  if ((event.ctrlKey || event.metaKey) && event.key==="Enter") {event.preventDefault();evaluate();}
});
$("run").addEventListener("click",evaluate);
(async()=>{
  try {
    let last;
    try {
      state.drafts=JSON.parse(sessionStorage.getItem("daxlab-drafts") || "{}") || {};
      state.jobs=JSON.parse(sessionStorage.getItem(jobsKey) || "{}") || {};
      last=sessionStorage.getItem("daxlab-selected");
    } catch (_) {}
    const data=await api("/api/catalog");
    state.tasks = data.tasks;
    state.enabled = data.enabled;
    renderNavigation();
    selectTask(state.tasks.some((t)=>t.id===last) ? last : state.tasks[0].id);
    await Promise.all(Object.entries(state.jobs).map(async ([task,id])=>{
      try {await follow(task,id);} catch (error) {state.results[task]={status:"error",message:error.message};}
    }));
    state.busy=false;
    renderResult();
  } catch (error) {$("taskTitle").textContent="工作台载入失败";$("prompt").textContent=error.message;}
})();

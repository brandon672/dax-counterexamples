"""Print- and keyboard-friendly, self-contained report for a submitted ledger."""
from decimal import Decimal
import json

from bench_report import h, matrix, model_label


STATES = {
    "eligible": "可计分", "human_disagreement": "手算与参考有分歧", "reference_error": "参考 DAX 执行错误",
    "reference_disagreement": "两份参考不一致", "insufficient": "信息不足", "unanswered": "未填写",
    "pass": "通过", "mismatch": "数值不符", "error": "执行错误", "excluded": "未计分",
}
ORIGINS = {"unspecified": "来源未填写", "project": "项目自编", "external": "外部填写者自报", "tool": "工具生成"}
SEEN = {"yes": "已看过", "no": "未看过", "unknown": "未确认"}
KEYS = {"Orders": "OrderID", "P": "PaymentID", "Sales": "LineID"}
TABLES = {"Orders": "订单", "P": "回款", "Sales": "销售明细"}

STYLE = """
:root{color-scheme:light;--ink:#162c30;--muted:#506568;--green:#07594d;--line:#cbd9d4}
*{box-sizing:border-box}body{margin:0;background:#f3f6f3;color:var(--ink);font:16px/1.57 "Segoe UI","Microsoft YaHei",sans-serif}
main{max-width:1120px;margin:auto;padding:34px 30px 64px}header,section{margin:0 0 28px}header{border-top:5px solid var(--green);padding-top:18px}
h1,h2,h3,p{margin:0 0 .6em}h1{font-size:clamp(1.65rem,4vw,2.5rem);line-height:1.22;overflow-wrap:anywhere}
h2{font-size:1.26rem}h3{font-size:1.02rem}small,.meta,.hint{color:var(--muted)}.meta{font-size:.9rem}
nav{display:flex;flex-wrap:wrap;gap:8px 20px;margin:14px 0}a{color:var(--green)}a:focus-visible,summary:focus-visible,.table-scroll:focus-visible{outline:3px solid #4091a1;outline-offset:2px}
.lead{background:#e3eee7;border-left:3px solid var(--green);padding:12px 16px}.table-scroll{overflow-x:auto;margin:8px 0 16px}
table{border-collapse:collapse;font-size:.93rem;width:100%;background:white;font-variant-numeric:tabular-nums}
td,th{text-align:left;vertical-align:top;padding:9px 12px;border-bottom:1px solid var(--line)}th{background:#e9efeb;color:#234942;white-space:nowrap}
details{border:1px solid var(--line);background:white;margin:8px 0;border-radius:6px;padding:0 14px}
summary{cursor:pointer;padding:10px 0;font-weight:600;overflow-wrap:anywhere}details[open]>summary{border-bottom:1px solid var(--line);margin-bottom:10px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f0f4f1;padding:12px;border-radius:4px;font-size:.87rem}code,.digest{overflow-wrap:anywhere}
.observation{display:block;font-variant-numeric:tabular-nums}.pass,.eligible{color:#125d42}.mismatch,.error,.reference_error,.reference_disagreement,.human_disagreement{color:#933626}
.diagnostic{font-size:.82rem;color:#8a3329;white-space:pre-wrap;overflow-wrap:anywhere}.blank{color:#505c70}.context,.reason{white-space:pre-wrap;overflow-wrap:anywhere}
footer{font-size:.82rem;color:var(--muted);border-top:1px solid var(--line);padding-top:14px}
@media(max-width:640px){main{padding:18px 12px 32px}td,th{padding:7px 8px}.table-scroll{max-width:100%}details{padding:0 10px}}
@media print{body{background:white}main{max-width:none;padding:0}nav{display:none}table{font-size:9pt}.table-scroll{overflow:visible}header{border-top:0}.diagnostic{font-size:8pt}}
"""


def number(value, task):
    if value is None:
        return '<span class="blank">BLANK（空白）</span>'
    if task == "07":
        pct = format(Decimal(str(value)) * 100, "f")
        if "." in pct:
            pct = pct.rstrip("0").rstrip(".")
        return h(pct + "%")
    return h(value)


def expectation(expected, task):
    if expected["kind"] in ("insufficient", "unanswered"):
        return h(STATES[expected["kind"]])
    return number(expected["value"], task)


def observation(item, task):
    if item["state"] == "error":
        return f'<span class="error">执行错误</span><div class="diagnostic">{h(item["error"])}</div>'
    return number(item["value"], task)


def history_view(report):
    revisions = []
    for idx, item in enumerate(report["history"], 1):
        draft = item["draft"]
        payload = json.dumps(draft, indent=2, ensure_ascii=False, allow_nan=False)
        revisions.append(f'<details><summary>修订 {idx} · {h(draft["title"])} · {h(item["digest"][:12])}</summary>'
                         f'<p class="meta digest">当前 SHA-256　{h(item["digest"])}<br>上一版　{h(item["parent"] or "初版")}</p>'
                         f'<pre>{h(payload)}</pre></details>')
    return '<section id="revisions"><h2>锁定的原始填写记录</h2>' + "".join(revisions) + '</section>'


def rows_view(draft):
    sections = []
    for table, records in draft["tables"].items():
        name = f"{TABLES[table]} · {table} · {len(records)} 行"
        if records:
            cols = list(records[0])
            body = matrix(cols, [[h(r[c]) for c in cols] for r in records], name)
        else:
            body = "<p>本表没有交易。</p>"
        sections.append(f'<details><summary>{h(name)}</summary>{body}</details>')
    return '<section id="transactions"><h2>原始交易</h2>' + "".join(sections) + '</section>'


def cell_view(cell, report, expanded):
    task = report["task"]
    scope, expected = cell["scope"], cell["expect"]
    place = f' · {scope["store"] or "全部门店"}' if task == "07" else ""
    key = cell["state"]
    title = f'{scope["id"]} · {scope["month"]}{place}'
    entries = [["填写者预期", expectation(expected, task), h(expected["reason"]) or "—"],
               ["Python 业务计算", number(cell["python"], task), "按题面从交易行计算"],
               ["原生参考 DAX", observation(cell["native"], task), "Power BI 引擎"]]
    for source in report["formulas"]:
        item = cell["candidates"][source["id"]]
        score = item["score"]
        entries.append([h(model_label(source["model"])), observation(item, task),
                        f'<strong class="{score}">{STATES[score]}</strong>'])
    # Keys link the scope to rows even when the selected order has several later receipts.
    ids = []
    for table, values in cell["rows"].items():
        joined = "、".join(map(str, values)) if values else "无"
        ids.append(f'{TABLES[table]}（{KEYS[table]}）　{h(joined)}')
    marker = " open" if expanded else ""
    return (f'<details{marker}><summary>{h(title)}　<span class="{key}">{h(STATES[key])}</span></summary>'
            + matrix(["来源", "结果", "理由或判定"], entries, title)
            + '<p class="context">纳入 Python 业务计算的交易编号<br>' + "<br>".join(ids) + '</p></details>')


def render_report(evaluation):
    report = evaluation
    draft = report["history"][-1]["draft"]
    author = draft["author"]
    info = report["summary"]
    task = report["task"]
    latest = len(report["history"])
    origin = ORIGINS[author["origin"]]
    attribution = author["name"] or "未署名"
    share = "同意公开收录" if author["share"] else "未授权公开收录"
    task_name = "订单批次" if task == "05" else "合计加权毛利率"
    comparison_rule = ("回款按整数金额精确比较。" if task == "05" else
                       "毛利率以原始比例比较，绝对及相对容差均为 1e-8；表中按百分比显示。")
    summary_rows = []
    for src in report["formulas"]:
        counts = info["candidates"][src["id"]]
        summary_rows.append([h(model_label(src["model"])), *(h(counts[k]) for k in ("pass", "mismatch", "error", "excluded"))])
    formulas = [f'<details><summary>原生参考 DAX</summary><pre>{h(report["reference_formula"])}</pre></details>']
    for src in report["formulas"]:
        formulas.append(f'<details><summary>{h(model_label(src["model"]))} · 归档初稿</summary>'
                        f'<pre>{h(src["expression"])}</pre><p class="meta digest">原始文件　{h(src["source"])}<br>'
                        f'候选编号　{h(src["id"])}<br>模型版本　{h(src["model_revision"])}<br>'
                        f'模型回答 SHA-256　{h(src["raw_sha256"])}</p></details>')
    totals = "　".join(f'{h(STATES[k])} {v}' for k, v in info["states"].items())
    first_finding = next((i for i, c in enumerate(report["cells"]) if c["state"] != "eligible"
                          or any(v["score"] != "pass" for v in c["candidates"].values())), 0)
    title = h(report["title"])
    body = [
        f'<header><p class="meta">DAX 反例实验室　/　自带账本复核　/　第 {task} 题 · {task_name}</p><h1>{title}</h1>',
        f'<p class="meta">{h(attribution)} · {origin} · 填写时是否看过相关示例：{SEEN[author["seen"]]} · {share} · 修订 {latest}</p>',
        '<nav aria-label="报告章节"><a href="#cells">逐格复核</a><a href="#transactions">原始交易</a>'
        '<a href="#formulas">执行的公式</a><a href="#revisions">填写历史</a></nav></header>',
        f'<section><h2>复核结果</h2><p class="lead">共 {info["scopes"]} 个筛选，有 {info["eligible"]} 格可计分，'
        f'{info["excluded"]} 格暂不计分。</p><p>{totals}</p>',
        matrix(["归档模型", "通过", "数值不符", "执行错误", "未计分"], summary_rows, "每个模型按筛选格的复核结果"),
        '<p class="hint">两份参考与已填写的数值或明确空白一致时，该格进入两个模型共同的计分范围。'
        f'模型执行错误单列。{comparison_rule}</p></section>',
        '<section id="cells"><h2>逐格复核</h2>',
        *[cell_view(cell, report, i == first_finding) for i, cell in enumerate(report["cells"])],
        '</section>', rows_view(draft),
        '<section id="formulas"><h2>执行的公式与业务口径</h2>',
        f'<p class="context">{h(report["contract"])}</p>', *formulas, '</section>', history_view(report),
        f'<footer><p>{h(report["engine"])} {h(report["engine_version"])}　·　原生记录 {h(report["recorded_utc"])}</p>'
        f'<p class="digest">本次锁定 SHA-256　{h(report["lock_sha256"])}<br>执行请求 SHA-256　{h(report["input_sha256"])}</p></footer>',
    ]
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title} · 账本复核</title><style>{STYLE}</style></head><body><main>'
            + "".join(body) + '</main></body></html>\n')

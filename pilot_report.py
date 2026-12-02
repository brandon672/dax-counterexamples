"""Offline paired-comparison report for the independent-ledger pilot."""
from collections import Counter
from pathlib import Path

from bench_report import h, matrix
from blank_study import STRATEGIES
from ledger_model import loads, validate_lock
from ledger_report import KEYS, STATES, STYLE, TABLES, expectation, number, observation
from pilot_score import aggregate


GROUPS = {"main": "外部主分析", "supplement": "补充个案", "internal": "工程对照"}
INTAKE_GROUPS = {**GROUPS, "duplicate": "重复收件", "excluded": "未纳入"}
CELL_STATES = {
    "eligible": STATES["eligible"], "duplicate": "重复筛选", "duplicate_conflict": "重复筛选的预期冲突",
    **{key: STATES[key] for key in (
        "reference_error", "reference_disagreement", "human_disagreement", "insufficient", "unanswered"
    )},
}
EXTRA_STYLE = """
.skip{position:absolute;left:-10000px}.skip:focus{position:static}
.eyebrow{color:var(--green);font-size:.85rem;font-weight:700;letter-spacing:.08em}
article{margin:18px 0 26px;min-width:0}h4{margin:1em 0 .4em}
.subline{font-size:.85rem;display:block;color:var(--muted);overflow-wrap:anywhere}
.fraction{white-space:nowrap}.empty{padding:.7em 1em;border-left:3px solid var(--line);background:white}
.state{font-weight:600}.exception{color:#873f24}.scope{overflow-wrap:anywhere}
a:focus-visible,summary:focus-visible,.table-scroll:focus-visible{outline:3px solid #126177;outline-offset:2px}
.table-scroll{scrollbar-color:#879e94 #e9efeb}.table-scroll td{overflow-wrap:anywhere}summary{min-height:40px}
section{scroll-margin-top:1rem}.reason{min-width:12em}.skip:focus{outline-offset:0}
@media print{details::details-content{display:contents}.skip{display:none}}
"""


def fraction(n, d, empty="无法估计"):
    if not d:
        return empty
    return f'<span class="fraction">{n} / {d}</span>'


def metric_table(stats, label):
    rows = []
    for arm, name in STRATEGIES.items():
        s = stats[arm]
        pairs = s["evaluable_pairs"]
        rows.append([
            h(name), fraction(s["pass"], s["eligible"]),
            str(s["error"]) if s["eligible"] else "无法评估",
            fraction(s["newly_pass"], s["original_fail"]),
            fraction(s["newly_fail"], s["original_pass"]),
            fraction(s["all_pass"], pairs, "无法评估"),
            str(s["gained_all"]) if pairs else "无法评估",
            str(s["lost_all"]) if pairs else "无法评估",
        ])
    return matrix(["处理策略", "通过 / 观察", "执行错误", "改对 / 原错", "改错 / 原对",
                   "全过 / 可评估组合", "获得全过", "失去全过"], rows, label)


def stratum(group, authors):
    name = GROUPS[group]
    members = [author for author in authors if author["group"] == group]
    ledgers = [ledger for author in members for ledger in author["ledgers"]]
    heading = f'<article id="group-{group}"><h3>{name}</h3>'
    if not ledgers:
        return heading + '<p class="empty">本组没有已复核账本，无法评估策略表现。</p></article>'
    cells = [cell for ledger in ledgers for cell in ledger["cells"]]
    flow = Counter(cell["state"] for cell in cells)
    samples = {sample for ledger in ledgers for sample in ledger["samples"]}
    people = len({author["participant"] for author in members})
    stats = aggregate(ledgers)
    counts = f'{people} 位作者' if group == "main" else f'{people} 个来源代号'
    return (heading + f'<p>{counts} · {len(ledgers)} 份账本 · {len(samples)} 条不同初稿 · '
            f'{len(cells)} 个收到的筛选 · {stats["original"]["eligible"]} 个初稿 × 可计分筛选</p>'
            + metric_table(stats, name + "策略对照")
            + '<details><summary>查看筛选计数</summary>'
            + matrix(["最终判定", "筛选格数"], [[text, str(flow[key])] for key, text in CELL_STATES.items()],
                     name + "筛选计数") + '</details></article>')


def scope_label(cell, task):
    parts = [cell["id"], cell["month"]]
    if task == "07":
        parts.append(cell["store"] or "全部门店")
    return " · ".join(parts)


def state_text(cell):
    final = CELL_STATES[cell["state"]]
    detail = ""
    if cell["initial_state"] != cell["state"]:
        detail += '<span class="subline">去重前　' + h(CELL_STATES[cell["initial_state"]]) + '</span>'
    if cell.get("duplicate_of") is not None:
        detail += '<span class="subline">首次筛选　' + h(cell["duplicate_of"]) + '</span>'
    color = "eligible" if cell["state"] == "eligible" else "exception"
    return f'<span class="state {color}">{h(final)}</span>' + detail


def reason(cell):
    return '<span class="reason">' + (h(cell["expect"]["reason"]) or "未填写理由") + '</span>'


def read_followups(row, locks_dir):
    """Read only the audited post-freeze suffix, preserving scope IDs across revisions."""
    later = row.get("later_digests", [])
    if not later:
        return []
    directory = Path(locks_dir).resolve()
    pinned = row["digest"]
    filenames = [later[-1], pinned, row["root_digest"], *row.get("registered_later_digests", [])]
    for name in dict.fromkeys(filenames):
        file = (directory / f"{name}.json").resolve()
        if file.parent != directory or not file.is_file():
            continue
        envelope = loads(file.read_text(encoding="utf-8-sig"))
        validate_lock(envelope)
        history = envelope["history"]
        ids = [rev["digest"] for rev in history]
        if ids[0] != row["root_digest"] or history[0]["draft"]["task"] != row["task"] or pinned not in ids:
            continue
        start = ids.index(pinned) + 1
        if ids[start:] != later:
            continue
        notes = []
        for index in range(start, len(history)):
            before, after = history[index - 1]["draft"], history[index]["draft"]
            old = {scope["id"]: scope for scope in before["scopes"]}
            new = {scope["id"]: scope for scope in after["scopes"]}
            changes = [{"id": sid, "before": old.get(sid), "after": new.get(sid)}
                       for sid in dict.fromkeys([*old, *new]) if old.get(sid) != new.get(sid)]
            tables = {}
            for table, new_rows in after["tables"].items():
                key = KEYS[table]
                left = {r[key]: r for r in before["tables"][table]}
                right = {r[key]: r for r in new_rows}
                if left != right:
                    tables[table] = {
                        "added": sorted(right.keys() - left.keys()),
                        "removed": sorted(left.keys() - right.keys()),
                        "modified": sorted(k for k in left.keys() & right.keys() if left[k] != right[k]),
                    }
            notes.append({"revision": index + 1, "digest": ids[index], "scopes": changes, "tables": tables})
        return notes
    raise ValueError("无法从收件快照还原与登记摘要逐版一致的后续修订。")


def later_scope_view(ledger, sid):
    task = ledger["task"]
    rows = []
    for revision in ledger.get("followups", []):
        for change in revision["scopes"]:
            if change["id"] != sid:
                continue
            pair = []
            for scope in (change["before"], change["after"]):
                if scope is None:
                    pair.append("该版本无此筛选")
                else:
                    pair.append(h(scope_label(scope, task)) + "<br>" + expectation(scope["expect"], task)
                                + "<br>" + reason(scope))
            rows.append([f'修订 {h(revision["revision"])}<span class="subline">{h(revision["digest"])}</span>', *pair])
    if not rows:
        return ""
    return matrix(["冻结后修订", "上版筛选、预期与理由", "新版筛选、预期与理由"], rows, "该筛选的后续修订")


def revision_view(ledger, anchor):
    revisions = ledger.get("followups", [])
    if not revisions:
        return ""
    rows = []
    for rev in revisions:
        tables = []
        for table, change in rev["tables"].items():
            actions = []
            for key, text in (("added", "新增"), ("removed", "移除"), ("modified", "更改")):
                if change[key]:
                    actions.append(text + " " + "、".join(map(str, change[key])))
            tables.append(f'{TABLES[table]}（{KEYS[table]}）　' + h("，".join(actions)))
        rows.append([f'修订 {h(rev["revision"])}<span class="subline">{h(rev["digest"])}</span>',
                     h("、".join(change["id"] for change in rev["scopes"])) or "无", "<br>".join(tables) or "无"])
    content = matrix(["版本与摘要", "发生变更的筛选编号", "交易变更与主键"], rows, "冻结后修订索引")
    frozen = {c["id"] for c in ledger["cells"]}
    new = dict.fromkeys(c["id"] for rev in revisions for c in rev["scopes"] if c["id"] not in frozen)
    for sid in new:
        content += f'<p>冻结后新增筛选　{h(sid)}</p>' + later_scope_view(ledger, sid)
    return (f'<details id="{anchor}"><summary>后续修订 · {len(revisions)} 个版本</summary>'
            '<p>本次评分使用冻结时的账本。下列变更按版本顺序保留。</p>' + content + '</details>')


def transaction_view(ledger, cell):
    task, tables = ledger["task"], ledger["tables"]
    keys = cell["rows"]
    totals = {}
    sections = []
    for table, ids in keys.items():
        pk = KEYS[table]
        wanted = set(ids)
        records = [r for r in tables[table] if r[pk] in wanted]
        totals[table] = records
        label = f'{TABLES[table]} · {table}（{pk}）'
        sections.append(f'<p>{h(label)}　' + (h("、".join(map(str, ids))) if ids else "无") + '</p>')
        if records:
            columns = list(records[0])
            sections.append(matrix(columns, [[h(r[c]) for c in columns] for r in records], label))
    if task == "05":
        payments = totals["P"]
        calc = (f'按下单月选中 {len(totals["Orders"])} 张订单，按订单编号关联到 {len(payments)} 笔回款。'
                f'回款金额合计 {sum(row["Amount"] for row in payments)}。')
    else:
        sales = totals["Sales"]
        revenue = sum(row["Revenue"] for row in sales)
        cost = sum(row["Cost"] for row in sales)
        calc = (f'选中 {len(sales)} 行销售明细。收入合计 {revenue}，成本合计 {cost}，'
                f'毛利合计 {revenue - cost}。'
                + ("总收入为零，毛利率取空白。" if not revenue else "毛利率为毛利合计除以收入合计。"))
    return '<p>' + h(calc) + '</p><details><summary>核对交易行和主键</summary>' + "".join(sections) + '</details>'


def cell_view(ledger, cell, anchor):
    task = ledger["task"]
    rows = []
    for sample, arms in cell["candidates"].items():
        for arm, item in arms.items():
            rows.append([h(sample), h(STRATEGIES[arm]), observation(item, task), h(STATES[item["score"]])])
    later = later_scope_view(ledger, cell["id"])
    return (f'<details id="{anchor}"><summary>{h(scope_label(cell, task))}　{state_text(cell)}</summary>'
            + matrix(["填写者预期", "填写时的理由", "Python 业务计算", "原生参考 DAX"],
                     [[expectation(cell["expect"], task), reason(cell), number(cell["python"], task),
                       observation(cell["gold"], task)]], "填写与双参考")
            + (f'<div id="{anchor}-later">{later}</div>' if later else "")
            + transaction_view(ledger, cell)
            + matrix(["初稿编号", "处理策略", "原生实际结果", "计分"], rows, "逐式实际结果") + '</details>')


def disputes(authors):
    rows = []
    for i, author in enumerate(authors):
        for j, ledger in enumerate(author["ledgers"]):
            task = ledger["task"]
            for k, cell in enumerate(ledger["cells"]):
                if cell["state"] == "eligible":
                    continue
                followup = any(change["id"] == cell["id"] for rev in ledger.get("followups", [])
                               for change in rev["scopes"])
                rows.append([h(author["participant"]) + '<span class="subline">' + GROUPS[author["group"]] + '</span>',
                             h(task), f'<a href="#cell-{i}-{j}-{k}">{h(scope_label(cell, task))}</a>',
                             state_text(cell), expectation(cell["expect"], task), reason(cell),
                             number(cell["python"], task), observation(cell["gold"], task),
                             f'<a href="#cell-{i}-{j}-{k}-later">查看修订前后原文</a>' if followup else "暂无该格修订"])
    if not rows:
        return '<p class="empty">当前没有可列出的未计分筛选。</p>'
    return matrix(["作者或来源", "题号", "筛选", "分歧或排除类别", "填写者原预期", "填写时的完整理由",
                   "Python 业务计算", "原生参考 DAX", "后续说明"], rows, "争议与未计分筛选")


def author_detail(author, i):
    parts = [f'<article><h3>{h(author["participant"])} · {GROUPS[author["group"]]}</h3>']
    for j, ledger in enumerate(author["ledgers"]):
        title = f'题 {ledger["task"]} · {ledger["title"]}'
        parts.append(f'<h4>{h(title)}</h4><p class="meta digest">锁定版本 SHA-256　{h(ledger["digest"])}</p>')
        for sample in ledger["samples"]:
            parts.append(f'<p class="scope"><strong>{h(sample)}</strong></p>')
            parts.append(metric_table(aggregate([ledger], sample), title + " " + sample))
        parts.append('<details><summary>追溯三种策略的表达式编号</summary>')
        parts.append(matrix(["初稿", "处理策略", "冻结表达式编号"],
                            [[h(sample), h(STRATEGIES[arm]), h(ident)] for sample, arms in ledger["formulas"].items()
                             for arm, ident in arms.items()], "冻结表达式编号"))
        parts.append('</details>')
        parts.append(revision_view(ledger, f"revisions-{i}-{j}"))
        parts.extend(cell_view(ledger, cell, f"cell-{i}-{j}-{k}") for k, cell in enumerate(ledger["cells"]))
    parts.append('<p class="meta digest">原生引擎　' + h(author["engine"]) + ' ' + h(author.get("engine_version", ""))
                 + '　原生请求 SHA-256　' + h(author.get("input_sha256", "未提供")) + '</p></article>')
    return "".join(parts)


def intake_view(rows, calibration):
    if not rows:
        if calibration:
            return '<p>本页使用项目随附的内部示例。</p>'
        return '<p class="empty">登记表有 0 条收件记录。外部参与人数和策略表现尚无观察。</p>'
    return matrix(["作者或来源代号", "题号", "收件分类", "判定原因"],
                  [[h(row["participant"]), h(row["task"]), h(INTAKE_GROUPS[row["group"]]),
                    h(row["reason"])] for row in rows], "收件登记")


def render(data):
    """Return a self-contained, keyboard-readable HTML report from verified pilot output."""
    calibration = data["mode"] == "calibration"
    title = "内部校准报告" if calibration else "独立账本试点报告"
    authors = data["authors"]
    intro = ("这次校准重放两份项目自编账本。下表展示工程对照，外部作者的结果需从实际收件单独计算。"
             if calibration else "本页是实际收件的本机工作副本。每位作者的锁定账本分别与两份参考核对。")
    parts = [f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
             '<meta name="viewport" content="width=device-width, initial-scale=1">'
             f'<title>{title} · DAX 反例实验室</title><style>{STYLE}{EXTRA_STYLE}</style>'
             '</head><body><a class="skip" href="#summary">跳到分组结果</a><main>'
             '<header><p class="eyebrow">DAX 反例实验室 · 独立账本试点</p>'
             f'<h1>{title}</h1><p class="lead">{intro}</p></header>'
             '<nav aria-label="报告章节"><a href="#summary">分组结果</a><a href="#intake">收件登记</a>'
             '<a href="#exceptions">争议与未计分筛选</a><a href="#evidence">逐人逐题复核</a></nav>'
             '<section id="summary"><h2>分组结果</h2>'
             '<p>“观察”指一条初稿在一个可计分筛选上的结果。改对与改错分别以原式算错和算对的格数为分母。'
             '同一作者、同一题、同一条初稿的可计分筛选全部通过，记为一个全过组合。执行错误计为失败。</p>']
    order = ("internal", "main", "supplement") if calibration else tuple(GROUPS)
    parts.extend(stratum(group, authors) for group in order)
    parts.extend(['</section><section id="intake"><h2>收件登记</h2>', intake_view(data["intake"]["rows"], calibration),
                  '</section><section id="exceptions"><h2>争议与未计分筛选</h2>', disputes(authors),
                  '</section><section id="evidence"><h2>逐人逐题复核</h2>'])
    if authors:
        parts.extend(author_detail(author, i) for i, author in enumerate(authors))
    else:
        parts.append('<p class="empty">尚无已复核账本。</p>')
    parts.append('</section></main></body></html>')
    return "".join(parts)

"""Render the paired study from verified traces. No native calls or policy decisions."""
from context_policy import STRATEGIES
from lab_paths import ROOT
from search_metrics import BUDGETS, SEEDS


REPORT = ROOT / "studies/context-search/budgets.md"
GROUPS = {"draft": "Frozen drafts", "control": "Faulty controls", "reference": "Official references"}
NAMES = {"law": "Law", "combined": "Combined"}


def _number(x, precision=2):
    return "—" if x is None else f"{x:.{precision}f}"


def _curve(row, intervals=True):
    def cell(point):
        text = _number(point["mean"])
        if intervals and point["budget"] != "All":
            text += f" [{point['p10']:g}–{point['p90']:g}]"
        return text

    return [NAMES[row["mode"]], row["strategy"], *map(cell, row["curve"]),
            _number(row["mean_qfc"]), _number(row["median_qfc"]), _number(row["auc"], 4)]


def _header():
    return ["Endpoint", "Policy", *map(str, BUDGETS), "Mean QFC", "Median QFC", "nAUC"]


def _table(header, rows):
    def line(values):
        return "| " + " | ".join(map(str, values)) + " |"

    return [line(header), line(["---"] * len(header)), *[line(row) for row in rows], ""]


def _panels(inventory):
    exact = [r for r in inventory if r.get("original_exact")]
    return [
        ("GPT-5.5 medium and low", [r for r in exact if r["label"].startswith("GPT-5.5")]),
        ("All previously exact drafts", exact),
        ("Official references", [r for r in inventory if r["group"] == "reference"]),
    ]


def _status(inventory):
    for label, rows in _panels(inventory):
        yield [label, len(rows), sum(r["cases"] for r in rows), sum(r["cells"] for r in rows),
               sum(r["law"] > 0 for r in rows), sum(r["oracle_only"] + r["law"] > 0 for r in rows),
               sum(r["runtime"] > 0 for r in rows)]


def _detail(row):
    numbers = [row["strategies"][s] for s in STRATEGIES]
    def cell(item):
        if item["mean_qfc"] is None:
            return "—"
        return f"{item['rate5']:.0%} / {item['mean_qfc']:.2f}"

    return [row["task"], row["label"], NAMES[row["mode"]], *map(cell, numbers)]


def show(result):
    for unit in ("probes", "requests"):
        print(f"\nBudget in {unit}. Cells are mean numbers of formulas detected.")
        print("Group", *_header())
        for row in result["summary"]:
            if row["unit"] == unit:
                print(row["group"], *_curve(row, intervals=False))
    print("\nPanel / formulas / probes / cells / law hits / combined hits / runtime")
    for row in _status(result["inventory"]):
        print(*row)
    print(f"{len(result['traces'])} paired trajectories, {len(SEEDS)} seeds.")


def render(result):
    stats, inventory = result["engine"], result["inventory"]
    lines = [
        "# Budgeted counterexample search", "",
        "The [protocol](protocol.md) fixes the policies, signals, budgets and estimands before the "
        "new capture (commit `a5f2264`). The pool and some of its outcomes were already known from "
        "[the preceding audit](README.md#unranked-scenario-pool). The comparison measures ordering "
        "on these inputs. It does not estimate performance on unseen tasks.", "",
        "Run `python lab.py probe search` to verify [the native recording](search.zip) and replay "
        "the four policies. Add `--traces runs/orders.json` to export zero-based pool indices and "
        "one-based first-hit costs. Each formula uses its own pool in the order returned by "
        "`scenarios(task_id, 1729)`.", "",
        f"One Power BI Desktop Tabular session opened {stats['catalog_sessions']} catalogs, "
        f"served {stats['evaluations']:,} requests in {stats['query_batches']:,} batches and took "
        f"{stats['elapsed_seconds']:.2f} seconds. The {sum(r['cases'] for r in inventory):,} "
        f"formula–probe combinations contain {sum(r['cells'] for r in inventory):,} observations. "
        f"Replaying {len(SEEDS)} paired order seeds per policy yields "
        f"{len(result['traces']):,} trajectories without new engine calls.", "",
        "## Previously exact formulas", "",
        "Panel counts are distinct formulas flagged anywhere in the pool. The GPT-5.5 panel is "
        "included in the 27-cell exact panel. Original correctness applies only to that frozen grid. "
        "Each official reference must agree with the Python oracle and satisfy every applicable law.", "",
        *_table(["Panel", "Formulas", "Probes", "Cells", "Law", "Combined", "Runtime"],
                _status(inventory)),
        "## Budget curves", "",
        "Each cell gives the mean number of distinct formulas detected and the interpolated "
        "10th–90th percentile range across scheduling seeds. All exhausts each pool. "
        "Law uses only candidate outputs. Combined also counts reference discrepancies. "
        "Runtime failures count toward cost only. Mean and median QFC and normalized area "
        "condition on reachable formula–seed pairs. For full cost N, area averages "
        "(N − QFC + 1) / N over every reachable pair. A dash indicates no reachable formula.", "",
    ]
    for unit, heading in (("probes", "Logical probes"), ("requests", "Cold native requests")):
        lines.extend([f"### {heading}", ""])
        if unit == "requests":
            lines.extend(["A physical edit costs two requests, a shared-ledger pair or triad one. "
                          "An incomplete next probe earns no credit and cannot be skipped.", ""])
        for group, label in GROUPS.items():
            rows = [r for r in result["summary"] if r["unit"] == unit and r["group"] == group]
            lines.extend([f"**{label} ({rows[0]['formulas']})**", "",
                          *_table(_header(), map(_curve, rows))])

    lines.extend(["## Individual formulas", "",
                  "Each policy cell gives the detection rate at five logical probes and mean QFC. "
                  "The table includes every originally faulty draft, any newly flagged draft and all "
                  "faulty controls. A dash means that even the full pool has no hit at that endpoint.", ""])
    for group in ("draft", "control"):
        keys = {(r["task"], r["label"]) for r in inventory if r["group"] == group
                and (not r.get("original_exact") or r["law"] or r["oracle_only"] or r["runtime"])}
        rows = [r for r in result["detail"] if r["group"] == group and (r["task"], r["label"]) in keys]
        lines.extend([f"### {GROUPS[group]}", "",
                      *_table(["Task", "Formula", "Endpoint", *STRATEGIES], map(_detail, rows))])
    lines.extend(["## Case inventory", "",
                  "The last three columns count disjoint outcomes per formula. Remaining probes "
                  "are consistent and exact. Runtime errors are reported independently.", ""])
    for group, label in GROUPS.items():
        rows = []
        for r in inventory:
            if r["group"] == group:
                original = ("Exact" if r["original_exact"] else "Wrong") if group == "draft" else "—"
                rows.append([r["task"], r["label"], original, r["cases"], r["law"],
                             r["oracle_only"], r["runtime"]])
        lines.extend([f"**{label}**", "",
                      *_table(["Task", "Formula", "Original 27", "Cases", "Law", "Oracle only", "Runtime"],
                              rows)])
    return "\n".join(lines)

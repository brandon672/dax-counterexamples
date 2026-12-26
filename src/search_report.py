"""Format the paired budget curves and per-formula results for the terminal and budgets.md."""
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
        "The four policies eventually visit every probe, so the practical difference is how many "
        "failures a reviewer can find before the budget runs out. After inspecting the first "
        "comparison, we revised how the scheduler assigns risk to each axis and breaks ties "
        "between families. We fixed the [revised protocol](protocol.md) at commit `7fc09b4` "
        "and replayed the same observations, leaving performance on unseen tasks untested.", "",
        f"In {stats['elapsed_seconds']:.2f} seconds, one Power BI Desktop Tabular session opened "
        f"{stats['catalog_sessions']} catalogs and served {stats['evaluations']:,} requests in "
        f"{stats['query_batches']:,} batches. Because the {sum(r['cases'] for r in inventory):,} "
        f"formula–probe combinations already contain all {sum(r['cells'] for r in inventory):,} "
        f"observations, replay across {len(SEEDS)} paired seeds per policy yields "
        f"{len(result['traces']):,} trajectories without further engine calls.", "",
        "The command `python lab.py probe search` verifies [the native recording](evidence.zip) "
        "and replays all four policies. With `--traces runs/orders.json`, it also exports the "
        "zero-based indices of the selected probes and the one-based costs of first detection. "
        "Each index refers to the pool returned by `scenarios(task_id, 1729)` for that indicator.", "",
        "## Previously exact formulas", "",
        "Each of the last three columns counts a formula once if any probe flags it. The GPT-5.5 "
        "drafts also appear in the larger group of drafts that passed the original 27-cell grid, "
        "so the two rows overlap. For the official references, a pass requires agreement with "
        "the Python oracle as well as compliance with every applicable law.", "",
        *_table(["Panel", "Formulas", "Probes", "Cells", "Law", "Combined", "Runtime"],
                _status(inventory)),
        "## Budget curves", "",
        "Under **Law**, the candidate’s own outputs must contradict a business rule. **Combined** "
        "also credits a discrepancy with the reference, even when two wrong answers agree. "
        "An execution failure consumes budget without counting as a detection.", "",
        "At each finite budget, the tables give the mean number of distinct formulas detected "
        "across scheduling seeds, with interpolated 10th–90th percentiles in brackets. "
        "**All** counts the formulas reachable when each pool is exhausted.", "",
        "Only reachable formula–seed pairs contribute to the mean and median queries to first "
        "counterexample (QFC) and the normalized area (nAUC). A first hit at QFC counts toward "
        "every integer budget through the full cost N, so nAUC averages (N − QFC + 1) / N "
        "over those pairs. A dash marks a group with no reachable formula.", "",
    ]
    for unit, heading in (("probes", "Logical probes"), ("requests", "Cold native requests")):
        lines.extend([f"### {heading}", ""])
        if unit == "probes":
            lines.extend(["A pair and a triad each cost one probe, even though a triad evaluates "
                          "the measure on both parts and their union.", ""])
        else:
            lines.extend(["A pair or triad on one ledger costs a single request, but a physical "
                          "edit costs two because the engine must evaluate both versions. If the "
                          "next probe exceeds the remaining budget, it earns no credit and the "
                          "scheduler cannot skip ahead to a cheaper probe.", ""])
        for group, label in GROUPS.items():
            rows = [r for r in result["summary"] if r["unit"] == unit and r["group"] == group]
            lines.extend([f"**{label} ({rows[0]['formulas']})**", "",
                          *_table(_header(), map(_curve, rows))])

    lines.extend(["## Individual formulas", "",
                  "For every originally faulty draft, any newly flagged draft and all faulty "
                  "controls, each policy column pairs the detection rate at five logical probes "
                  "with mean QFC. A zero rate can still accompany a later hit, while a dash means "
                  "the full pool contains no hit at that endpoint.", ""])
    for group in ("draft", "control"):
        keys = {(r["task"], r["label"]) for r in inventory if r["group"] == group
                and (not r.get("original_exact") or r["law"] or r["oracle_only"] or r["runtime"])}
        rows = [r for r in result["detail"] if r["group"] == group and (r["task"], r["label"]) in keys]
        lines.extend([f"### {GROUPS[group]}", "",
                      *_table(["Task", "Formula", "Endpoint", *STRATEGIES], map(_detail, rows))])
    lines.extend(["## Case inventory", "",
                  "Here each row counts probes for one formula, so several failures can reflect "
                  "the same defect. The last three columns separate law violations, discrepancies "
                  "found only by comparison and runtime errors. Every remaining probe satisfies "
                  "its law and agrees with the reference.", ""])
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

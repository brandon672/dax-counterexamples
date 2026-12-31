"""Prepare blank schedules and matched cards from archived, synthetic DAX examples."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import permutations, product
import json
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
STUDIES = HERE.parent
TASKS = {
    "P": ("openai-4.1-16384/03", "Paying customers",
          'Count distinct customers with a nonblank ID and Status = "Paid" in the selected '
          'stores and dates. Count each customer once across stores. Return zero for none.'),
    "R": ("openai-4.1-mini-16384/07", "Returning customers",
          "Count distinct buyers in the selected stores and dates who bought at any store "
          "before the earliest selected date. Each sale has a buyer. Return zero for none."),
    "O": ("openai-4.1-16384/09", "Outstanding orders",
          "Count distinct orders in the selected stores still outstanding at the end of the "
          "last selected day. Include earlier openings. An order counts from its opening day "
          "until, but excluding, its delivery day. A missing delivery date means undelivered. "
          "All lines of an order share its store and dates. Return zero for none."),
}
ARMS = "NFM"
EXPECTED = {"P": (0, None), "R": (1, 0), "O": (2, 1)}
ROW_COUNTS = {"P": (6, 1), "R": (15, 2), "O": (12, 2)}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def schedules():
    """Each display order occurs with all three cyclic rotations of a task order."""
    for arms in permutations(ARMS):
        keys = tuple(dict(zip(ARMS, TASKS))[arm] for arm in arms)
        for shift in range(3):
            yield tuple(zip(keys[shift:] + keys[:shift], arms))


def archived(file, key):
    with ZipFile(STUDIES / file) as bundle:
        return json.loads(bundle.read(key))


def screen_case(task, key, tid):
    ledger = next(l for l in task["ledgers"] if l["id"] == "screen")
    rows, = (v for k, v in ledger["tables"].items() if k not in ("D", "E"))
    trace = archived("repair/screen-witnesses.zip", "traces.json")[key]["trace"]
    require([r["LineID"] for r in rows] == trace["initial"], "Screen identifiers changed")
    small = [r for r in rows if r["LineID"] in trace["minimal"]]
    require(trace["one_minimal"] and {e["removed"] for e in trace["certificate"]
                                      if not e["matches"]} == set(trace["minimal"]), "Screen proof")
    for ids in [trace["initial"], trace["minimal"]]:
        verdict = next(e["verdict"] for e in trace["evaluations"] if e["remaining"] == ids)
        require(verdict["matches"] and (verdict["expected"], verdict["actual"]) == EXPECTED[tid],
                "Unmatched screen results")
    coord = json.loads((STUDIES / "repair/screen-feedback.json").read_bytes())[key]
    require([small] == list(coord["rows"].values()), "Screen reduction differs")
    return [coord["coordinate"]["entity"]], coord["coordinate"]["date"], rows, small


def returning_case(formula):
    # The stimulus is the idle-store comparison, not the different three-row public demo.
    record, = (r for r in archived("context-search/evidence.zip", "derived/minimal.json")
               if r["source"] == "pool" and r["task"] == "07" and r["label"] == "GPT-4.1 mini")
    digest = sha256(json.dumps(formula, ensure_ascii=False).encode()).hexdigest()
    require(digest == record["formula_sha256"] and record["trace"]["one_minimal"], "Pool proof")
    data = []
    for ledger, receipt in (("initial", "before"), ("case", "after")):
        case = record[ledger]
        rows = case["tables"]["Sales"]
        data.append(rows)
        selected = case["right"]["entities"]
        day, = case["right"]["dates"]
        require(selected == ["A", "I"] and day == "2032-09-07", "Pool coordinate")
        # Recount the expected answer from facts, independent of the candidate's other cell.
        prior = {r["Buyer"] for r in rows if r["SaleDate"] < day}
        today = {r["Buyer"] for r in rows if r["SaleDate"] == day and r["Store"] in selected}
        cell = record[receipt]["cells"][1]
        require(not cell["error"] and (len(today & prior), cell["actual"]) == EXPECTED["R"],
                "Unmatched pool results")
    return selected, day, *data


def card(tid, arm):
    key, title, rule = TASKS[tid]
    frozen = json.loads((STUDIES / "cross-model/freeze.json").read_bytes())
    task = next(t for t in frozen["tasks"] if t["id"] == key.split("/")[1])
    formula = archived("cross-model/six-settings.zip", key + ".json")["expression"]
    stores, date, full, small = returning_case(formula) if tid == "R" else screen_case(task, key, tid)
    require((len(full), len(small)) == ROW_COUNTS[tid] and all(r in full for r in small), "Rows")
    expected, actual = EXPECTED[tid]
    lines = [f"# {title}", "", rule, "", "## Model", ""]
    for table, cols in task["schema"].items():
        lines.append("- " + table + " (" + ", ".join(f"{k} {v}" for k, v in cols.items()) + ")")
    lines += ["", "Active, one-way filters from the one side to the many side", ""]
    for rel in task["relationships"]:
        require(rel["active"], "Relationship changed")
        lines.append(f"- {rel['toTable']}[{rel['toColumn']}] → {rel['fromTable']}[{rel['fromColumn']}]")
    lines += ["", "## Measure expression", "", "```dax", formula, "```", "",
              f"Selected stores {', '.join(stores)}. Selected date {date}.",
              f"Expected {expected}. Observed {'BLANK' if actual is None else actual}.",
              "", "Identify the exact expression that causes this discrepancy and explain how it "
              "changes the value here. Then submit one corrected expression for the full business rule."]
    if arm != "N":
        rows = full if arm == "F" else small
        names = list(rows[0])
        lines += ["", "## Fact rows", "", "| " + " | ".join(names) + " |",
                  "| " + " | ".join("---" for _ in names) + " |"]
        for row in rows:
            lines.append("| " + " | ".join("BLANK" if row[n] is None else str(row[n])
                                            for n in names) + " |")
    return "\n".join(lines)


def check():
    slots = list(schedules())
    require(len(set(slots)) == len(slots) == 18, "Schedule size")
    for i in range(3):
        counts = Counter(s[i] for s in slots)
        require(counts == Counter({p: 2 for p in product(TASKS, ARMS)}), "Period imbalance")
    for i, keys in enumerate([TASKS, ARMS]):
        orders = Counter(tuple(pair[i] for pair in s) for s in slots)
        require(orders == Counter({key: 3 for key in permutations(keys)}), "Order imbalance")
    for tid in TASKS:
        n, f, m = [card(tid, a) for a in ARMS]
        for stimulus, size in zip([f, m], ROW_COUNTS[tid]):
            base, table = stimulus.split("\n\n## Fact rows\n\n")
            require(base == n and len(table.splitlines()) == size + 2, "Stimulus mismatch")
    require(len((HERE / "observations.csv").read_text().splitlines()) == 1, "Template must stay empty")
    print("Design only. 18 schedule slots, 9 matched cards, no participant records.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_mutually_exclusive_group(required=True)
    actions.add_argument("--check", action="store_true")
    actions.add_argument("--schedule", action="store_true", help="Print the blank allocation design")
    actions.add_argument("--card", nargs=2, metavar=("TASK", "DISPLAY"), help="P/R/O and N/F/M")
    args = cli.parse_args()
    if args.card:
        if args.card[0] not in TASKS or args.card[1] not in set(ARMS):
            cli.error("Expected P/R/O followed by N/F/M")
        print(card(*args.card))
    elif args.schedule:
        for i, s in enumerate(schedules(), 1):
            print(f"{i:02}", *[f"{task}-{arm}" for task, arm in s])
    else:
        check()

"""Rebuild every empirical table from replay outputs, then check the printed paper.

The workflow verifies the upstream recordings separately. No rendering libraries,
network, external model files or native engine are needed for the checks here.
"""
import argparse
import csv
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

from check_context import (AUTHOR, ROOT, cells, check_links, load, pdf_pages, require,
                           screens, table)

BASE = ROOT / "studies/context-generalization"
PAPER = ROOT / "studies/papers/en/semantic-audit"
SITE = ROOT / "docs/semantic-audit.pdf"


def read(name):
    with (BASE / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def total(items, column):
    return sum(int(r[column]) for r in items)


def count(items, field):
    return sum(bool(int(row[field])) for row in items)


def archive():
    study, = load("cross-model/six-settings.zip", "six-settings/summary")
    first = cells(screens(study))[-1][1:]
    inventory = read("posthoc-inventory.csv")
    panels = {p: [r for r in inventory if r["panel"] == p] for p in
              ("wrong", "control", "exact", "reference")}
    wrong = panels["wrong"]
    require(len(wrong) == int(first[3]) and len(panels["exact"]) == int(first[2]), "draft linkage")
    rows = []
    for p, title in zip(panels, ("Faulty drafts", "Planted controls", "Previously exact", "References")):
        group = panels[p]
        a, b = ({(r["task"], r["setting"]) for r in group if int(r[k])} for k in ("A", "B"))
        require(len(a | b) == count(group, "C"), "union")
        rows.append([title, len(group), len(a), len(b), len(a & b), len(a-b), len(b-a), len(a | b),
                     count(group, "D")])
    require([(r["task"], r["setting"]) for r in wrong if int(r["B"]) and not int(r["A"])] ==
            [("07", "GPT-4.1 mini")], "unique relational draft")
    require(count([r for r in wrong if r["six"]], "six") == count(wrong, "A")
            and all(bool(int(r["six"])) == bool(int(r["A"])) for r in wrong), "restricted baseline")
    gap = [total(wrong, k) for k in ("probes", "both", "C", "D", "D_only", "C_only")]
    figures = [
        table(["Generation", "Slots", "Executable", "Exact", "Faulty", "Detail escapes", "Mixed escapes"],
              [["Archived", *first]]),
        table(["Panel", "N", "P", "F", "Both", "P only", "F only", "Union", "D"], rows),
        table(["Unit", "Total", "Both", "Union", "D", "D only", "Union only"], [["Draft-probe pairs", *gap]])]
    return figures, rows[0], gap


def policies():
    source = read("posthoc-curves.csv")
    effects = read("posthoc-sensitivity.csv")
    omit, = [r for r in effects if (r["unit"], r["detector"], r["omit"], r["excluded"]) ==
             ("probes", "B", "draft", "07 Qwen2.5-Coder-7B")]
    rows = []
    for policy, title in [("random", "Random"), ("round_robin", "Round robin"),
                          ("static_ast", "Static AST"), ("adaptive", "Adaptive")]:
        def cost(unit, method):
            r, = [r for r in source if (r["panel"], r["unit"], r["detector"], r["policy"]) ==
                  ("wrong", unit, method, policy)]
            return float(r["mean"])
        values = [cost("probes", "B"), float(omit[policy]), cost("probes", "C"), cost("requests", "C")]
        rows.append([title, *(f"{v:.2f}" for v in values)])
    return table(["Order", "F", "F less Qwen", "Union", "Union requests"], rows)


def conditioning():
    source = read("conditions/development.csv")
    rows, sets = [], []
    for method, title in [("baseline-v2", "Original"), ("conditioned-v1", "Conditioned")]:
        group = [r for r in source if r["generator"] == method]
        controls = [r for r in group if r["role"] in ("correct", "equivalent")]
        faults = [r for r in group if r not in controls]
        sets.append({r["case"] for r in faults if int(r["violations"])})
        rows.append([title, total(group, "requests"), f'{total(group, "eligible")}/{total(group, "contexts")}',
                     f'{total(group, "boundary_bins")}/{total(group, "possible_bins")}',
                     sum(r["outputs"] == "1" for r in group), f'{len(sets[-1])}/{len(faults)}',
                     f'{count(controls, "violations")}/{len(controls)}'])
    require(sets[0] < sets[1], "conditioned detection sets")
    details = []
    for case, label in [("amount", "High amount"), ("status", "Paid"), ("positive", "Positive"),
                        ("restricted", "Paid excluded by domain")]:
        a, b = sorted((r for r in source if r["case"] == case and r["role"] != "correct"),
                      key=lambda r: r["generator"])
        details.append([label, a["eligible"], b["eligible"], a["violations"], b["violations"]])
    return [table(["Inputs", "Calls", "Matches", "Bins", "Constant", "Faults", "False alarms"], rows),
            table(["Variant", "Matches A", "Matches B", "Alarms A", "Alarms B"], details)]


def shapes():
    source = read("matrix/matrix.csv")
    with ZipFile(BASE / "matrix/matrix.zip") as z:
        record = json.loads(z.read("receipts.json"))
    rows, sets = [], []
    for method, title in [("filters", "Filters"), ("mixed", "With groups")]:
        group = [r for r in source if r["arm"] == method]

        def hits(role):
            subset = [r for r in group if r["role"] == role]
            fired = {r["name"] for r in subset if int(r["filter_hits"]) + int(r["matrix_hits"])}
            return fired, f"{len(fired)}/{len(subset)}"

        sets.append(hits("fault")[0])
        rows.append([title, total(group, "requests"), total(group, "cells"),
                     hits("fault")[1], hits("correct")[1], total(group, "skipped_laws"),
                     total([r for r in group if r["role"] == "diagnostic"], "failed_cells")])
    proofs = record["proofs"]
    require(sets[0] < sets[1] and sets[1] - sets[0] == set(proofs), "matrix-only failures")
    reduced = []
    for key, rec in proofs.items():
        trace = rec["trace"]
        dd = trace["trace"]
        cert = dd["certificate"]
        require(dd["one_minimal"] and all(c["matches"] is False for c in cert)
                and sorted(c["removed"] for c in cert) == sorted(dd["minimal"]), "deletion certificate")
        reduced.append([key.replace("_", " "), len(trace["initial"]["tables"]["Sales"]),
                        len(trace["case"]["tables"]["Sales"]), len(cert), len(rec["receipts"])])
    sums = [sum(r[i] for r in reduced) for i in range(1, 5)]
    require(sums[-1] == record["total"]["evaluations"] - record["stats"]["evaluations"], "proof calls")
    reduced.append(["All", *sums])
    witness = proofs["scope_double"]["trace"]["after"]["cells"]
    require(witness[0]["members"] == witness[1]["members"] and
            witness[0]["visible_by_table"] == witness[1]["visible_by_table"], "matched views")
    view = [[r["shape"], r["members"]["entities"][0], r["members"]["dates"][0],
             ",".join(map(str, r["visible_rows"])), r["one"][0], r["scope"][0], r["actual"]] for r in witness]
    require(rows[0][1:3] == rows[1][1:3], "matched budgets")
    return [table(["Views", "Calls", "Cells", "Faults", "False alarms", "Opt-outs", "Error cells"], rows),
            table(["View", "Store", "Day", "Sale ID", "Single", "In scope", "Sales"], view),
            table(["Witness", "Rows before", "Rows after", "Deletions", "Proof calls"], reduced)], \
        record["runs"]["scope_double"]["expression"], len(proofs)


def intake():
    with ZipFile(ROOT / "studies/external-validation/intake.zip") as z:
        report = json.loads(z.read("results.json"))
        stats = list(csv.DictReader(z.read("sources-summary.csv").decode().splitlines()))
        files = list(csv.DictReader(z.read("excluded.csv").decode().splitlines()))
    require(report["definitions"] == total(stats, "total") == len(files)
            and report["projected"] == report["registered_tasks"] == 0, "structural stop")
    require(next(r for r in files if r["target"] == "S02-0001")["reasons"] == "ambiguous_axes",
            "industrial example")
    rows = [[r[k] for k in ("source", "domain", "tables", "relationships", "total", "scanned", "projected")]
            for r in stats]
    remaining = [r for r in files if r["source"] != "S04"]
    cols = ["Source", "Domain", "Tables", "Links", "Defined", "Scanned", "Rebuilt"]
    dev = read("fidelity/inventory.csv")
    demo = []
    for name in sorted({r["model"] for r in dev}):
        items = [r for r in dev if r["model"] == name]
        demo.append([name, len(items), *[sum(r[key] == "True" for r in items)
                     for key in ("reconstructable", "executed", "tested")]])
    return [table(["Development version", "Defined", "Rebuilt", "Executed", "Tested"], demo),
            table(cols, rows, 2),
            table(["Files", "Nonempty", "Definitions", "Rebuilt", "Outside S04", "Enrolled"],
                  [[len(stats), report["nonempty"], len(files), report["projected"], len(remaining),
                    report["registered_tasks"]]], 0)], report


def results():
    history, r, gap = archive()
    matrix, expression, added = shapes()
    census, ext = intake()
    paths, = load("context-search/evidence.zip", "derived/trajectories")
    with ZipFile(BASE / "conditions/development.zip") as z:
        panel = json.loads(z.read("native.json"))
    with ZipFile(BASE / "matrix/matrix.zip") as z:
        views = json.loads(z.read("receipts.json"))
    inv = read("posthoc-inventory.csv")
    require(views["version"] == panel["version"], "development engine")
    methods = table(["Archive", "Indicators", "Probes", "Orders", "Seeds", "Tested inputs"],
                    [["Replay", len({x["task"] for x in inv}),
                      total([x for x in inv if x["panel"] == "reference"], "probes"),
                      len(paths), len({p["seed"] for p in paths}),
                      total([x for x in inv if x["panel"] == "wrong"], "checked")]])
    units = table(["Development", "Tabular", "Formulas", "Calls per arm per formula", "Seed"],
                  [["Conditioned rows", panel["version"], len(panel["assignments"]),
                    len(panel["indices"]), panel["seed"]],
                   ["Matrix views", views["version"], len(views["runs"]),
                    len(views["runs"]["revenue"]["mixed"]), "Fixed"]])
    abstract = (f"Scalar checks flagged {r[2]} of {r[1]} faulty drafts. Relations added {r[6]}, "
                f"yet the union missed {gap[4]} of {gap[3]} discrepant probes. "
                f"Matrix queries exposed {added} additional planted faults in a separate development panel. "
                f"Of {ext['definitions']} definitions in the registered external queue, "
                f"{ext['projected']} met the reconstruction requirements.")
    return [history[0], methods, units, *history[1:], policies(), *conditioning(),
            *matrix, *census], abstract, expression


def plain(block):
    """Printed text omits Markdown delimiters and hyperlink destinations."""
    if block.startswith("| "):
        return " ".join(x for row in cells(block) for x in row)
    if block.startswith("~~~"):
        return " ".join(block.splitlines()[1:-1])
    return re.sub(r"\[([^]]+)\]\(https://[^)]+\)", r"\1",
                  block.lstrip("# ").replace("**", "").replace(chr(96), ""))


def check_text(md):
    check_links(md)
    expected, abstract, expression = results()
    pages = [page.strip().split("\n\n") for page in md.strip().replace(chr(96)*3, "~~~").split("\n---\n")]
    require(len(pages) == 9, "page breaks")
    tables = [b for page in pages for b in page if b.startswith("| ")]
    require(tables == expected, "evidence table mismatch")
    require(abstract in pages[0] and pages[0][1] == AUTHOR + " (brandon672)", "abstract or byline")
    dax, = [b for page in pages for b in page if b.startswith("~~~dax")]
    require("".join(plain(dax).split()) == "".join(expression.split()), "native expression mismatch")
    # Empirical numerals live in the derived abstract or tables. These identifiers
    # also occur in prose, independently of sample sizes and outcomes.
    for page in pages:
        for b in page:
            if b in (abstract, pages[0][1]) or b.startswith(("| ", "~~~", "[", "#")):
                continue
            text = re.sub(r"\[(?:[1-9]|10)\]|\b(?:EXT-1|S02-0001|S04|1-minimal|GPT-4\.1|Qwen2\.5-Coder-7B)\b",
                          "", b)
            require(not re.search(r"\d", text), "unverified numerical claim: " + text[:100])
    return pages


def verify(md, pdf, mirror):
    pages = check_text(md)
    require(pdf == mirror, "Pages copy differs")
    printed = pdf_pages(pdf, md.splitlines()[0][2:])
    for n, (blocks, runs) in enumerate(zip(pages, printed, strict=True), 1):
        # Body text in this all-ASCII edition is compared in reading order,
        # independent of font runs, wrapping, running heads and folios.
        actual = "".join("".join(runs[4:]).split())
        expected = "".join("".join(map(plain, blocks)).split())
        require(actual == expected, f"PDF body mismatch on page {n}")
    uris = re.findall(rb"/URI\s*\(([^)]+)\)", pdf)
    links = re.findall(r"\]\((https?://[^)]+)\)", md)
    require(list(dict.fromkeys(u.decode() for u in uris)) == links, "PDF link actions")


def replay():
    """Verify the study inputs before reading the derived CSVs, even outside Git."""
    studies = ("context-generalization/reassess.py", "context-generalization/conditions/compare_inputs.py",
               "context-generalization/matrix/compare_shapes.py", "context-generalization/fidelity/verify_models.py",
               "external-validation/census.py", "developer-study/design.py")
    for name in studies:
        subprocess.run([sys.executable, "-B", str(ROOT / "studies" / name), "--check"], cwd=ROOT, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--tables", action="store_true")
    mode.add_argument("--replay", action="store_true", help="Verify all source studies offline first")
    args = parser.parse_args()
    if args.tables:
        tables, abstract, expression = results()
        print("\n\n".join([abstract, expression, *tables]))
    else:
        if args.replay:
            replay()
        verify(PAPER.with_suffix(".md").read_text("utf-8"), PAPER.with_suffix(".pdf").read_bytes(),
               SITE.read_bytes())
        print("Verified evidence tables, abstract, DAX, PDF page text, links and Pages copy.")

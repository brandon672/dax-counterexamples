"""Recompute the v3 report tables and check the reviewed manuscript and Pages copy.

Run with --tables to print fresh Markdown. No rendering packages or engine required.
The main replay workflow separately reconstructs the source JSON from native receipts.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import mean, median
import sys
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from context_reduce import size
from context_scenarios import scenarios

PAPER = ROOT / "studies/papers/en/context-search"
# Bind the reviewed, LF-normalized Markdown to the exact published PDF bytes.
REVIEWED_PAIR = "390c0dde67b560aeacd67ff5dba0507eb3e241bbbbf9eeb114c67324c7cf2047"
PINS = {
    "cross-model/six-settings.zip": "34c6a88d972f76a84c38ef9c9ff1ed072a367acb8aa7588916f8a6e390b64610",
    "context-search/evidence.zip": "646de4d4aef07239194df671a85639fb7e45286e1df1022c08ca02b72a6b360b",
    "context-search/cegis-results.zip": "e9abe3490f17bfb0fb6c6e9649836cb8d530a6b93cc9382a3cfab8c0f2805694",
}
POLICIES = {"random": "Random", "round_robin": "Rotation", "static_ast": "Static", "adaptive": "Adaptive"}
BUDGETS = (1, 2, 3, 5, 8, 12, 20, "All")


def require(condition, label):
    if not condition:
        raise ValueError(f"Context paper mismatch in {label}")


def load(name, *members):
    path = ROOT / "studies" / name
    require(sha256(path.read_bytes()).hexdigest() == PINS[name], name)
    with ZipFile(path) as archive:
        return [json.loads(archive.read(f"{key}.json")) for key in members]


def table(header, rows, labels=1):
    def line(values):
        require(len(values) == len(header), header)
        return "| " + " | ".join(map(str, values)) + " |"
    return "\n".join([line(header), line(["---"] * labels + ["---:"] * (len(header)-labels)),
                      *map(line, rows)])


def screens(study):
    rows = []
    for key, label in zip(("medium", "low", "openai-4.1-16384", "openai-4.1-mini-16384",
                           "qwen-coder-7b", "phi4-mini"),
                          ("GPT-5.5 medium", "GPT-5.5 low", "GPT-4.1", "GPT-4.1 mini",
                           "Qwen2.5-Coder-7B", "Phi-4-mini"), strict=True):
        slots = list(study["tasks"][key].values())
        bad = [r for r in slots if r["executable"] and r["hidden_wrong"]]
        rows.append([label, len(slots), sum(r["executable"] for r in slots),
                     sum(r["all_27_correct"] for r in slots), len(bad),
                     *[sum(r[s] for r in bad) for s in ("detail_screen", "mixed_screen")]])
    totals = [sum(col) for col in list(zip(*rows))[1:]]
    require(totals == [60, 35, 24, 11, 1, 2], "screen denominators")
    errors = {(r["setting"], r["task"], r["ledger"], r["level"], r["entity"], r["expected"], r["actual"])
              for r in study["counterexamples"]}
    require({("openai-4.1-mini-16384", "07", "screen", "grand total", None, 2, 0),
             ("qwen-coder-7b", "07", "screen", "detail", "Ash", 0, None),
             ("qwen-coder-7b", "07", "holdout-a", "subtotal", "Cedar", 2, 3),
             ("openai-4.1-16384", "03", "screen", "detail", "Alder", 0, None)} <= errors,
            "screening witnesses")
    return table(["Setting", "Slots", "Ran", "Exact", "Wrong", "Detail", "Mixed"], rows + [["All", *totals]])


def laws():
    labels = {
        "idle_member_invariance": "Idle member", "irrelevant_row_invariance": "Irrelevant row",
        "duplicate_buyer_invariance": "Repeat buyer", "line_split_invariance": "Split a line",
        "cutoff_invariance": "Fixed cutoff", "additive_partition": "Addition",
        "non_negative_subadditivity": "Distinct count", "convex_combination_bounds": "Convex bounds",
        "weighted_partition_identity": "Weighted identity", "peak_partition": "Date peak",
        "peak_upper_bound": "Entity peak bound",
    }
    pools = {f"{n:02}": scenarios(f"{n:02}", 1729) for n in range(1, 11)}
    counts = Counter((k, r["axiom"]) for k, cases in pools.items() for _, r in cases)
    require(len(counts) == 38 and set(labels) == {a for k, a in counts}, "task-law bindings")
    rows = []
    for name, label in labels.items():
        tasks = [t for t in pools if counts[t, name]]
        shapes = {"Triad" if "union" in r else "Pair" for t in tasks for _, r in pools[t] if r["axiom"] == name}
        require(len(shapes) == 1, label)
        rows.append([shapes.pop(), label, ", ".join(tasks), sum(counts[t, name] for t in tasks)])
    require([sum(r[-1] for r in rows if r[0] == k) for k in ("Pair", "Triad")] == [468, 216], "probe mix")
    return table(["Shape", "Relation", "Indicators", "Cases"], rows, 3)


def inventory(quadrants):
    rows = []
    for key, label in (("draft", "Drafts"), ("control", "Controls"), ("reference", "References")):
        group = [r for r in quadrants if r["group"] == key]
        values = [sum(r[x] for r in group) for x in ("metamorphic_violation", "oracle_only_discrepancy",
                                                     "runtime_error", "consistent_and_exact")]
        rows.append([label, len(group), *values, sum(values)])
    require(rows[-1][2:] == [0, 0, 0, 684, 684], "native reference")
    return table(["Panel", "Formulas", "Law", "Diff. only", "Error", "Exact", "Cases"], rows)


def budgets(paths, report):
    """Derive QFC, conditional area and means directly from the paired first hits."""
    require(len(paths) == 4400 and {p["seed"] for p in paths} == set(range(20)), "seed inventory")
    rows = []
    for mode, endpoint in (("law", "L"), ("combined", "L+R")):
        for key, label in POLICIES.items():
            group = [p for p in paths if p["group"] == "draft" and p["strategy"] == key]
            hits = [p for p in group if p[mode]]
            require(len(group) == 700 and len(hits) == (160 if mode == "law" else 220), "reachable trials")
            for unit in ("probes", "requests"):
                qfc = [p[mode][unit] for p in hits]
                area = mean((p[unit] - p[mode][unit] + 1) / p[unit] for p in hits)
                curve = [sum(k == "All" or n <= k for n in qfc) / 20 for k in BUDGETS]
                rec, = [r for r in report["summary"] if (r["strategy"], r["mode"], r["unit"], r["group"])
                        == (key, mode, unit, "draft")]
                require(curve == [x["mean"] for x in rec["curve"]] and mean(qfc) == rec["mean_qfc"]
                        and median(qfc) == rec["median_qfc"] and abs(area - rec["auc"]) < 1e-10, label)
                if unit == "probes":
                    if mode == "law" and key == "adaptive":
                        at_five = rec["curve"][3]
                        require((at_five["p10"], at_five["p90"]) == (6.0, 7.1)
                                and max(qfc) <= 12, "adaptive spread")
                    rows.append([f"{endpoint} {label}", *[f"{v:.2f}" for v in curve[:-1]], int(curve[-1]),
                                 f"{mean(qfc):.2f}", int(median(qfc)), f"{area:.4f}"])
                elif mode == "law" and key == "adaptive":
                    require(curve[5] == 7.40 and round(mean(qfc), 2) == 4.60, "physical requests")
    return table(["Policy", *BUDGETS, "Mean", "Med.", "Area"], rows)


def bounds(records):
    rows = []
    for tid in sorted({r["task"] for r in records}):
        group = [r for r in records if r["task"] == tid]
        scope, counts = group[0]["scope"], group[0]["counts"]
        require(all(r["scope"] == scope and r["counts"]["errors"] == 0 for r in group), tid)
        require(all(r["certificate"] and r["certificate"]["version"] == "17.0.83.18"
                    for r in group if r["group"] == "reference"), "bounded references")
        rows.append([tid, scope["raw_ledgers"], scope["canonical_ledgers"], counts["selections"],
                     counts["laws"], len(group), sum(bool(r["certificate"]) for r in group)])
    require([sum(r["counts"][k] for r in records) for k in ("native_cells", "laws")] == [34141, 42608],
            "bounded work")
    require([sum(row[i] for row in rows) for i in (2, 3, 5, 6)] == [358, 4200, 22, 13], "finite totals")
    control, = [r for r in records if r["task"] == "07" and r["group"] == "control"]
    require(not control["violations"] and control["counts"]["different"] == 33, "bounded control")
    return table(["Task", "Labeled", "Reps", "Filters", "Laws", "Runs", "Pass"], rows)


def reductions(records):
    rows, reasons = [], Counter()
    for source, group, label in [("pool", "draft", "Ordinary drafts"), ("bounded", "draft", "Bounded drafts"),
                                 ("pool", "control", "Multi-table controls")]:
        batch = [r for r in records if (r["source"], r["group"]) == (source, group)]
        values = [sum((Counter(size(r[k])) for r in batch), Counter()) for k in ("initial", "case")]
        before, after = [v["rows"] for v in values]
        members = [v["entities"] + v["dates"] for v in values]
        checks = 0
        for r in batch:
            trace = r["trace"]
            require(trace["one_minimal"] and [c["removed"] for c in trace["certificate"]] == trace["minimal"],
                    "deletion coverage")
            for entry in trace["certificate"]:
                verdict = trace["evaluations"][entry["evaluation"]]["verdict"]
                require(not verdict["matches"] and not entry["matches"], "deletion verdict")
                if label == "Ordinary drafts":
                    reasons[verdict["reason"]] += 1
                checks += 1
        require(checks == after + members[1], "all rows and members")
        rows.append([label, len(batch), f"{before} to {after}", f"{1-after/before:.2%}",
                     f"{members[0]} to {members[1]}", checks])
    require(reasons == Counter(contract_precondition_lost=35, changed_failure_signature=7,
                               self_consistent=2, consistent_and_exact=2), "deletion reasons")
    require(sum(r[1] for r in rows) == 18 and sum(r[-1] for r in rows) == 91, "certificate totals")
    growth, = [r for r in records if r["task"] == "08"]
    require(growth["after"]["weights"] == [9, 60] and
            [len(growth["case"]["tables"][k]) for k in ("Reports", "Sales")] == [4, 3], "growth example")
    return table(["Source", "Proofs", "Fact rows", "Removed", "Members", "Checks"], rows)


def repair(report, public_log):
    rows = []
    require([len(public_log[k]) for k in ("commercial", "qwen")] == [56, 32], "two-turn panels")
    for log in public_log.values():
        for event in log:
            payload = event["model"]["raw"]["payload"]
            require([payload[k] for k in ("model", "temperature", "top_k", "seed", "max_tokens")]
                    == ["qwen-coder-7b", 0, 1, 42, 1024], "frozen decoder")
    vetoes = [r for r in public_log["qwen"] if r["decision"]["event"]["rejected"]]
    require(len(vetoes) == 2 and all(r["model"]["key"] == "qwen-coder-7b/07" and
            Counter(k.split(".")[0] for k in r["decision"]["event"]["regressions"])
            == Counter(screen=8, pool=4) for r in vetoes), "public vetoes")
    drafts = report["scores"]["qwen"]["drafts"]
    require(drafts["reduced"]["qwen-coder-7b/07"]["lost_cells"] == 12 and
            drafts["numeric"]["qwen-coder-7b/03"]["errors"] == 18, "held-out regressions")
    for key, label in (("commercial", "GPT"), ("qwen", "Qwen")):
        panel = report["scores"][key]
        transitions = panel["transitions"]
        public = report["public"][key]
        require(sum(r["calls"] for r in public.values()) == 8 * len(transitions), "turn count")
        for arm in ("numeric", "unreduced", "reduced", "guarded"):
            pairs = [(item["before"], item[arm]) for item in transitions.values()]
            require(all(len(a) == len(b) == 18 for a, b in pairs), "hidden coordinates")
            cells = [(x, y) for a, b in pairs for x, y in zip(a, b, strict=True)]
            scores = dict(exact_solved=sum(b.count("pass") == 18 for _, b in pairs),
                          gained_cells=sum(x != "pass" and y == "pass" for x, y in cells),
                          lost_cells=sum(x == "pass" and y != "pass" for x, y in cells),
                          correct_cells=sum(y == "pass" for _, y in cells),
                          errors=sum(y == "error" for _, y in cells))
            require(scores == panel["totals"][arm], label + arm)
            rows.append([label, arm, f"{scores['exact_solved']}/{len(pairs)}", scores["gained_cells"],
                         scores["lost_cells"], f"{scores['correct_cells']}/{len(cells)}", scores["errors"],
                         public[arm]["rejected"]])
    return table(["Drafts", "Arm", "Solved", "Gain", "Loss", "Correct", "Errors", "Vetoes"], rows, 2)


def evidence_tables():
    study, = load("cross-model/six-settings.zip", "six-settings/summary")
    report, paths, quads, scope, examples = load("context-search/evidence.zip",
        "derived/budgets", "derived/trajectories", "derived/quadrants", "derived/bounded", "derived/minimal")
    repairs, public = load("context-search/cegis-results.zip", "report", "public")
    inv = [r for r in report["inventory"] if r["group"] == "draft"]
    def ids(r):
        return r["task"], r["label"]

    missed = {ids(r) for r in inv if r["oracle_only"] and not r["law"]}
    recovered = {ids(r) for r in scope if r["group"] == "draft" and r["violations"]}
    require(missed == {("03", "GPT-4.1"), ("03", "Qwen2.5-Coder-7B"), ("04", "GPT-4.1 mini")}
            and missed <= recovered and len(recovered) == 5, "bounded recovery")
    require(len(inv) == 35 and sum(bool(r["law"]) for r in inv) == 8
            and all(r["original_exact"] == (r["law"] + r["oracle_only"] == 0) for r in inv),
            "prior exactness")
    require(sum(r["group"] == "control" and bool(r["law"]) for r in report["inventory"]) == 10,
            "ordinary control panel")
    require(sum(r["cells"] for r in report["inventory"]) == 8724
            and report["engine"]["evaluations"] == 4512, "observations")
    require(sum(r["unchanged"] for r in repairs["public"]["commercial"].values()) == 46, "copy rate")
    witness, = [r for r in examples if r["source"] == "bounded" and r["task"] == "04"]
    require(witness["after"]["weights"] == [1, 1] and
            [c["actual"] for c in witness["after"]["cells"]] == [-1, -0.5, -2/3], "weighted witness")
    return [screens(study), laws(), inventory(quads), budgets(paths, report),
            bounds(scope), reductions(examples), repair(repairs, public)]


def check_links(markdown):
    """Validate manuscript destinations offline, before rendering or checking the digest."""
    # Read the whole destination so a space cannot silently truncate a bad URL.
    targets = re.findall(r"\]\(([^)]*)\)", markdown)
    targets += re.findall(r"(?m)^\[[^\]\n]+\]:[ \t]*(.*)$", markdown)
    targets += re.findall(r"<(https?://[^>]+)>", markdown)
    for target in targets:
        label = f"link {target!r}"
        require(target and not re.search(r"%(?![0-9a-fA-F]{2})", target), label)
        decoded = unquote(target, errors="strict")
        require(decoded.isprintable() and not re.search(r'[\s<>"`{}|\\^]', decoded), label)
        url = urlsplit(target)
        if url.scheme or url.netloc:
            require(url.scheme in ("https", "http") and url.hostname
                    and url.username is None and url.port != 0, label)
        else:
            path = unquote(url.path)
            require(not Path(path).anchor, label)
            dest = (PAPER.parent / path).resolve() if path else PAPER.with_suffix(".md")
            require(dest.is_relative_to(ROOT) and dest.exists(), label)


def verify(markdown, pdf, mirror):
    check_links(markdown)
    observed = re.findall(r"(?m)(?:^\|[^\n]+\n)+", markdown + "\n")
    expected = evidence_tables()
    require(len(observed) == len(expected), "table inventory")
    for number, (body, derived) in enumerate(zip(observed, expected, strict=True), 1):
        require(body.rstrip() == derived, f"table {number}")
    require(pdf.startswith(b"%PDF-") and pdf == mirror, "Pages PDF")
    digest = sha256(markdown.encode("utf8") + b"\0" + pdf).hexdigest()
    require(digest == REVIEWED_PAIR, f"reviewed source/PDF pair ({digest})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tables", action="store_true", help="Print the evidence-derived tables for review")
    if parser.parse_args().tables:
        print("\n\n".join(evidence_tables()))
    else:
        verify(PAPER.with_suffix(".md").read_text(encoding="utf8"), PAPER.with_suffix(".pdf").read_bytes(),
               (ROOT / "docs/context-search.pdf").read_bytes())
        print("Verified manuscript links, seven evidence tables, the reviewed source/PDF pair and the identical Pages copy.")

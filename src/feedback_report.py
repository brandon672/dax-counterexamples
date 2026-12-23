"""Generate the paired-feedback study appendix from evaluated formula records."""

from itertools import groupby


METRICS = (
    ("execution_pass", "Execution"),
    ("development_pass", "Development"),
    ("heldout_pass", "Held-out"),
    ("transfer_pass", "Transfer"),
)
# This identifier is part of the frozen request and response keys.
TARGETED_ARM = "codex"
ARMS = {"generic": "Generic", "located": "Rule-based", TARGETED_ARM: "Task-specific"}
SPLITS = {"transfer": 0, "heldout": 1, "dev": 2, "base": 3, "probe": 4}


def _pairs(rows):
    grouped = {}
    for row in rows:
        parent, arm = row["parent"], row["arm"]
        if arm not in ARMS:
            raise ValueError(f"Unknown feedback arm: {arm}")
        group = grouped.setdefault(parent, {})
        if arm in group:
            raise ValueError(f"Duplicate feedback record for {parent}/{arm}")
        group[arm] = row
    if not grouped:
        raise ValueError("No paired feedback records")
    for parent, group in grouped.items():
        if not {"generic", "located"} <= group.keys():
            raise ValueError(f"Incomplete generic/located pair: {parent}")
        if len({(r["task"], r["model"], r["localized"]) for r in group.values()}) != 1:
            raise ValueError(f"Task, model or localization differs within {parent}")
        if not group["located"]["localized"]:
            shared = ["feedback", "extracted", "checks", *(k for k, _ in METRICS)]
            if any(group["generic"][k] != group["located"][k] for k in shared):
                raise ValueError(f"Unlocalized fallback differs from its generic result: {parent}")
    return [grouped[k] for k in sorted(grouped)]


def _total(label, rows):
    counts = [str(sum(r[key] for r in rows)) if rows else "—" for key, _ in METRICS]
    lengths = [len(r["feedback"]) for r in rows]
    length_text = f"{sum(lengths) / len(lengths):.1f} ({min(lengths)}–{max(lengths)})" if lengths else "—"
    return "| " + " | ".join([label, str(len(rows)), *counts, length_text]) + " |"


def _code(text):
    """Preserve the feedback body even when it contains Markdown or backticks."""
    runs = [sum(1 for _ in run) for ch, run in groupby(text) if ch == "`"]
    fence = "`" * max([3, *(n + 1 for n in runs)])
    return f"{fence}text\n{text}\n{fence}"


def _paired_example(group):
    """Select the same scope in each arm, preferring transfer and disagreement."""
    observations = {}
    for arm, row in group.items():
        observations[arm] = {(c["split"], c["case"], c["scope"]): c for c in row["checks"]}
    keys = set(observations["generic"])
    if any(set(by_key) != keys for by_key in observations.values()):
        raise ValueError(f"Different check inventories for {group['generic']['parent']}")
    if not keys:
        return None
    def order(key):
        same = len({(by_key[key]["state"], by_key[key]["actual"]) for by_key in observations.values()}) == 1
        return (same, SPLITS[key[0]], key[1], key[2])
    key = min(keys, key=order)
    cells = {arm: by_key[key] for arm, by_key in observations.items()}
    if len({c["expected"] for c in cells.values()}) != 1:
        raise ValueError(f"Reference values differ between feedback arms at {key}")
    return key, cells


def _value(value):
    return "BLANK" if value is None else str(value)


def build_report(rows):
    """Render counts per original formula and comparisons only on shared parents."""
    pairs = _pairs(rows)
    located = [p for p in pairs if p["located"]["localized"]]
    unresolved = [p for p in pairs if not p["located"]["localized"]]
    special = [p for p in pairs if TARGETED_ARM in p]
    ran = {arm: sum(p[arm]["execution_pass"] for p in pairs) for arm in ("generic", "located")}
    lines = [
        "# Can a diagnostic rescue a failed DAX draft?", "",
        f"Paired feedback study · {len(pairs)} failed drafts from the v1.0 benchmark", "",
        f"The rules matched {len(located)} drafts. The share of revisions that ran on every cell was "
        f"{ran['generic']}/{len(pairs)} with generic feedback and {ran['located']}/{len(pairs)} with rule-based feedback.", "",
        "## Outcomes by draft", "",
        "Execution allows any number or valid BLANK. Each split requires a match on every cell. "
        "The final column gives mean feedback length and range.", "",
        "| Drafts and feedback | N | Ran | Dev | Held-out | Transfer | Characters |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, group in (("All", pairs), ("Matched", located), ("Unmatched", unresolved)):
        for arm in ("generic", "located"):
            lines.append(_total(f"{label} · {ARMS[arm]}", [p[arm] for p in group]))
    lines += [
        "", f"Both conditions reused the same generic result for each of the {len(unresolved)} unmatched drafts.", "",
        "## Changes on the same draft", "",
        "A gain means only the rule-based revision passed. A loss means only the generic one passed.", "",
        "| Drafts | Outcome | Gained | Lost | Both passed | Both failed |", "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for label, subset in (("All", pairs), ("Matched", located)):
        for key, title in METRICS:
            outcomes = [(p["generic"][key], p["located"][key]) for p in subset]
            counts = [str(outcomes.count(pair)) for pair in ((False, True), (True, False), (True, True), (False, False))]
            lines.append("| " + " | ".join([label, title, *counts]) + " |")
    lines += ["", "---", "", "## Additional task-specific hints", ""]
    if special:
        lines += [
            f"Only {len(special)} selected drafts received a third revision request. Each included a "
            "separately generated hint about that draft. The table compares all three conditions on those drafts alone.", "",
            "| Task | Model | Feedback | Ran | Dev | Held-out | Transfer | Chars |",
            "| --- | --- | --- | --- | --- | --- | --- | ---: |",
        ]
        for group in special:
            for arm in ARMS:
                r = group[arm]
                passes = ["Pass" if r[key] else "Fail" for key, _ in METRICS]
                lines.append("| " + " | ".join([r["task"], r["model"], ARMS[arm], *passes, str(len(r["feedback"]))]) + " |")
        lines += ["", "Feedback appears below in the original language. Each example uses the same ledger and "
                  "filter across revisions. Selection favors cells where outputs differ, then transfer cells.", ""]
        for index, group in enumerate(special):
            if index:
                lines += ["---", ""]
            base = group["generic"]
            lines += [f"### Task {base['task']} · {base['model']}", ""]
            for arm in ARMS:
                lines += [ARMS[arm], "", _code(group[arm]["feedback"]), ""]
            example = _paired_example(group)
            if example:
                (split, case, scope), cells = example
                reference = _value(cells["generic"]["expected"])
                lines += [f"Ledger `{case}`, filter `{scope}` ({split}). The expected value was {reference}.", ""]
                for arm in ARMS:
                    c = cells[arm]
                    if not group[arm]["extracted"]:
                        observation = "no formula could be extracted"
                    elif c["state"] == "error":
                        observation = "execution failed"
                    else:
                        outcome = "match" if c["state"] == "pass" else "mismatch"
                        observation = f"returned {_value(c['actual'])} ({outcome})"
                    lines.append(f"- {ARMS[arm]} · {observation}.")
                lines.append("")
    else:
        lines += ["No drafts received a task-specific hint in this subset.", ""]
    lines += ["## Interpretation", "",
              "The rules were written after inspecting the failed drafts. Their coverage depends on the "
              "selected tasks. The original held-out ledgers are public. The new synthetic ledgers test "
              "different transactions under the same contracts and filters. Performance on independent "
              "business data remains unknown.", "",
              "The two models shared task descriptions, and each model attempted multiple tasks. "
              "Message length, wording and source varied together. These paired observations cannot "
              "separate the effects of those changes.", ""]
    return "\n".join(lines)

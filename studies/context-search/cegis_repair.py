"""Two-turn paired DAX repair. Dry runs and archive replay require no model or engine."""
import argparse
from dataclasses import dataclass, field
from hashlib import sha256
import json
from math import ceil, isclose, isfinite
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from context_axioms import check, prepare


ARMS = ("numeric", "unreduced", "reduced", "guarded")
ROUNDS = 2
INPUT_LIMIT, FRAMING, OUTPUT_LIMIT = 16384, 1024, 1024
BUDGET_NUSD = 800_000_000
FULL = "gpt-4.1-2025-04-14"
MINI = "gpt-4.1-mini-2025-04-14"
LOCAL = "local:qwen2.5-coder-7b"
# Nanodollars per token, as reserved in studies/cross-model/standard.py.
RATES = {FULL: (2000, 8000), MINI: (400, 1600), LOCAL: (0, 0)}
# Freeze eligibility once. Do not select drafts by looking up test outcomes here.
PANEL = {
    "openai-4.1-16384": ("GPT-4.1", ("03", "05", "09")),
    "openai-4.1-mini-16384": ("GPT-4.1 mini", ("02", "04", "07", "09")),
}
REQUEST_PIN = "67f634ea738790889fd7227ee776f4c1efc2da232d49fcd6d91b30ba1ee95521"
SCREEN_PIN = "49a0e34bcac14a9a80d4a7d5e68e29e3ea347b04679afabff08cd0d36aecbbb3"
ERROR = "execution_error"


def compact(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, sort_keys=True, allow_nan=False)


def digest(value):
    return sha256(compact(value).encode()).hexdigest()


def pinned(path, pin):
    value = json.loads(path.read_text(encoding="utf8"))
    if digest(value) != pin:
        raise ValueError(f"Unexpected input digest for {path.name}")
    return value


def sides(case):
    return ("left", "right") if "left" in case else ("a", "b", "union")


def _screen(task, observations):
    grid = task["screen"]
    entities, dates = grid["entities"], grid["dates"]
    if (grid["id"] != "screen" or observations["selected_entities"] != entities
            or observations["selected_dates"] != dates):
        raise ValueError("Inconsistent screening axes.")
    coords = [(e, d) for e in entities for d in dates] + [(e, None) for e in entities] + [(None, None)]
    failures = {(c["entity"], c["date"]): c for c in observations["errors"]}
    if len(coords) != 9 or not failures.keys() <= set(coords):
        raise ValueError("Invalid screening grid.")
    current = {}
    for i, (coord, target) in enumerate(zip(coords, task["expected"], strict=True)):
        item = failures.get(coord, {"expected": target, "actual": target})
        if item["expected"] != target:
            raise ValueError("Screen feedback contradicts the sealed oracle.")
        current[f"screen.{i}"] = item["actual"]
    return coords, current


def panel():
    """Read only public screening inputs and synthetic cases, never full task factories."""
    public = pinned(HERE / "cegis-screens.json", SCREEN_PIN)
    requests = pinned(HERE.parent / "repair/requests.json", REQUEST_PIN)["jobs"]
    jobs = {}
    for lane, (label, tids) in PANEL.items():
        for tid in tids:
            key = f"{lane}/{tid}"
            original = requests[key + "/A"]["request"]
            prompt, rest = original["input"].split("\n\nRevise your previous expression once.")
            expr, obs = rest.split("Previous expression:\n")[1].split("\n\nScreening observations ")
            task = public["tasks"][tid]
            coords, initial = _screen(task, json.loads(obs.split("\n", 1)[1]))
            targets = dict(zip(initial, task["expected"], strict=True))
            cases = {}
            for r in public["witnesses"]:
                if (r["task"], r["label"]) != (tid, label):
                    continue
                if digest(expr) != r["formula_sha256"]:
                    raise ValueError("Wrong original formula for the frozen witness.")
                for version, state in (("initial", "before"), ("case", "after")):
                    case, cells = r[version], r[state]
                    name = f"{r['source']}.{version}"
                    expected = public["targets"][digest([tid, case, cells])]
                    cases[name] = case
                    for side, cell, target in zip(sides(case), cells, expected, strict=True):
                        if cell["error"]:
                            raise ValueError("An initial counterexample must be executable.")
                        initial[f"{name}.{side}"] = cell["actual"]
                        targets[f"{name}.{side}"] = target
            if set(cases) != ({"pool.initial", "pool.case"} |
                              ({"bounded.initial", "bounded.case"} if tid in ("03", "07") else set())):
                raise ValueError("Incomplete synthetic inventory.")
            jobs[key] = dict(task=task, prompt=prompt, original=expr, coords=coords,
                             model=original["model"], cases=cases, initial=initial, targets=targets)
    return jobs


def _passed(job, actual):
    """A passing relation and a numerically correct side are separate obligations."""
    if actual.keys() != job["targets"].keys():
        raise ValueError("The complete screen and bank must be evaluated.")
    passed = set()
    for key, target in job["targets"].items():
        v = actual[key]
        if v == ERROR:
            continue
        if v is not None and (type(v) not in (int, float) or not isfinite(v)):
            raise ValueError("Expected a finite number, BLANK, or an explicit error.")
        eps = 1e-8 if job["task"]["id"] == "04" or key.startswith("screen.") else 0
        if v is target or (v is not None and target is not None and
                           isclose(v, target, rel_tol=eps if key.startswith("screen.") else 0, abs_tol=eps)):
            passed.add(key)
    for name, case in job["cases"].items():
        values = [actual[f"{name}.{s}"] for s in sides(case)]
        law = prepare(job["task"]["id"], case)
        if ERROR not in values and check(law, values, [False] * len(values)) == "self_consistent":
            passed.add(name + ".law")
    return passed


def _describe(job, key, values):
    if key.startswith("screen."):
        location = job["coords"][int(key.split(".")[1])]
    else:
        name, side = key.rsplit(".", 1)
        case = job["cases"][name]
        if side == "law":
            return [key, case["axiom"], [values[f"{name}.{s}"] for s in sides(case)]]
        location = case[side]
    return [key, location, job["targets"][key], values[key]]


def _ledger(tables):
    # Lossless column-oriented header, rows in fixture order.
    return {k: [list(rows[0]), *[[row[field] for field in rows[0]] for row in rows]] if rows else []
            for k, rows in tables.items()}


def feedback(job, arm, actual):
    passed = _passed(job, actual)
    grid = job["task"]["screen"]
    result = {"screen_scope": [grid["entities"], grid["dates"]],
              "errors": [_describe(job, k, actual) for k in job["targets"]
                         if k.startswith("screen.") and k not in passed]}
    # Keep the screen identical across arms. Only the synthetic ledger changes.
    if arm not in ARMS:
        raise ValueError("Unknown feedback arm.")
    for name, case in job["cases"].items():
        if name.endswith(".case") != (arm in ("reduced", "guarded")):
            continue
        label = name.split(".")[0]
        views = []
        for side in sides(case):
            key = f"{name}.{side}"
            if arm != "numeric" or key not in passed:
                view = _describe(job, key, actual)
                view[0] = f"{label}.{side}"
                views.append(view)
        if arm == "numeric":
            result["errors"].extend(views)
            continue
        item = {"views": views, "law": case["axiom"], "tables": _ledger(case["tables"])}
        if "right_tables" in case:
            item["right_tables"] = _ledger(case["right_tables"])
        result[label] = item
    return result


@dataclass
class Trial:
    job: dict
    arm: str
    model: str = MINI
    log: list = field(default_factory=list, init=False)

    def __post_init__(self):
        if self.arm not in ARMS or self.model not in (*RATES, "original"):
            raise ValueError("Unsupported protocol.")
        if self.model == "original":
            self.model = self.job["model"]
        self.incumbent = self.job["original"]
        self.actual = self.job["initial"].copy()
        self.protected = _passed(self.job, self.actual)
        self.regression = None

    def request(self):
        if len(self.log) >= ROUNDS:
            raise ValueError("Trial already closed.")
        evidence = feedback(self.job, self.arm, self.actual)
        if self.regression:
            evidence["rejected"] = self.regression
        instructions = ("Return only a revised DAX measure expression. Preserve passing cases. "
                        "If all pass, return the expression unchanged. Observations give ID, filters, "
                        "expected and actual. Null means BLANK or rolled up on an axis. "
                        "Screen filters are [entity,date]. The first row of each table lists columns.")
        text = self.job["prompt"] + "\nCurrent expression:\n" + self.incumbent + "\n" + compact(evidence)
        if reserved(instructions, text) > INPUT_LIMIT:
            raise ValueError("Prompt exceeds the offline reservation. Do not dispatch or truncate.")
        return dict(model=self.model, temperature=0, max_output_tokens=OUTPUT_LIMIT, store=False,
                    instructions=instructions, input=text)

    def advance(self, proposal, evaluate):
        """Inject an expression locally. No transport, API key lookup or model runner."""
        request = self.request()
        if not isinstance(proposal, str) or not proposal.strip():
            proposal = ""
        values = (evaluate(self.job, proposal) if proposal else
                  dict.fromkeys(self.job["targets"], ERROR))
        passed = _passed(self.job, values)
        losses = sorted(self.protected - passed)
        rejected = self.arm == "guarded" and (bool(losses) or ERROR in values.values())
        self.log.append(dict(request_sha256=digest(request), expression=proposal, rejected=rejected,
                             regressions=losses, passed=sorted(passed), actual=values.copy()))
        self.regression = None
        if rejected:
            self.regression = dict(expression=proposal, execution_error=ERROR in values.values(),
                                   regressions=[_describe(self.job, k, values) for k in losses])
        else:
            self.incumbent, self.actual = proposal, values.copy()
            self.protected = self.protected | passed if self.arm == "guarded" else passed

    def advance_native(self, proposal, session):
        """Judge a supplied revision on public inputs. There is no model transport."""
        self.advance(proposal, lambda job, expr: _public_values(job, expr, session))


ENGINE = "Microsoft Power BI Desktop Tabular (msmdsrv)"
PROJECT = ('"CandidateValue", IF(ISNUMBER([RawCandidate]), [RawCandidate], BLANK()), '
           '"CandidateError", NOT (ISNUMBER([RawCandidate]) || ISBLANK([RawCandidate]))')


def _query(view, grouped):
    """Public-only protocol 5 queries. Importing context_native would construct private fixtures."""
    stores = ", ".join('"' + e.replace('"', '""') + '"' for e in view["entities"])
    dates = ", ".join(f'dt"{d}"' for d in view["dates"])
    filters = f"TREATAS({{{stores}}}, 'E'[Entity]), TREATAS({{{dates}}}, 'D'[Date])"
    if not grouped:
        return f"""EVALUATE SELECTCOLUMNS(
            CALCULATETABLE(ROW("RawCandidate", IFERROR([Candidate], TRUE())), {filters}),
            {PROJECT})"""
    return f"""EVALUATE SELECTCOLUMNS(
        SUMMARIZECOLUMNS(
            ROLLUPADDISSUBTOTAL('E'[Entity], "EntityRolled", 'D'[Date], "DateRolled"),
            {filters}, "Keep", 1, "RawCandidate", IGNORE(IFERROR([Candidate], TRUE()))),
        "EntityKey", 'E'[Entity],
        "DayKey", IF(ISBLANK('D'[Date]), BLANK(), FORMAT('D'[Date], "yyyy-MM-dd")),
        "EntityRolled", [EntityRolled], "DateRolled", [DateRolled], {PROJECT})"""


def _matrix(request, session):
    raw = session.evaluate(request)
    result = raw["result"]
    if (raw["input_sha256"] != digest(request) or result["engine"] != ENGINE
            or not isinstance(result["version"], str) or not result["version"].strip()):
        raise ValueError("Unbound native observation.")
    matrix = result["axes"]["dimension"]["matrix"]
    rows, errors = matrix["rows"], matrix["errors"]
    if (not isinstance(rows, list) or not isinstance(errors, list)
            or errors and (rows or len(errors) != 1 or errors[0]["batch"] != 0)):
        raise ValueError("Malformed native matrix.")
    for row in rows:
        v, error = row["CandidateValue"], row["CandidateError"]
        if (type(error) is not bool or error and v is not None
                or v is not None and (type(v) not in (int, float) or not isfinite(v))):
            raise ValueError("Invalid native value or error bit.")
    return raw, None if result["definition_error"] is not None or errors else rows


def _public_values(job, expression, session):
    task = job["task"]
    schema = {k: task[k] for k in ("schema", "measure_table", "relationships")}
    screen = task["screen"]

    def run(tables, view, grouped=False):
        request = {"protocol": 5, "task": dict(schema, id="cegis-" + task["id"]),
                   "case": {"tables": tables}, "formula": expression, "reference": None,
                   "queries": {"dimension": {"matrix": [_query(view, grouped)], "scalar": []}}}
        _, rows = _matrix(request, session)
        if rows is None:
            return [ERROR] * (9 if grouped else 1)
        keys = job["coords"] if grouped else [None]
        by_key = {}
        for row in rows:
            key = (row["EntityKey"], row["DayKey"]) if grouped else None
            if grouped and (row["EntityRolled"] is not (key[0] is None)
                            or row["DateRolled"] is not (key[1] is None)):
                raise ValueError("Inconsistent rollup flags.")
            by_key[key] = ERROR if row["CandidateError"] else row["CandidateValue"]
        if set(by_key) != set(keys) or len(rows) != len(keys):
            raise ValueError("Incomplete native observations.")
        return [by_key[k] for k in keys]

    values = {f"screen.{i}": v for i, v in enumerate(run(screen["tables"], screen, True))}
    for name, case in job["cases"].items():
        for side in sides(case):
            tables = case.get("right_tables", case["tables"]) if side == "right" else case["tables"]
            values[f"{name}.{side}"], = run(tables, case[side])
    return values


def _lock(trials, *, jobs=None):
    """Recheck all histories and freeze the complete panel before private scoring."""
    jobs = panel() if jobs is None else jobs
    if set(trials) != {(key, arm) for key in jobs for arm in ARMS}:
        raise ValueError("Final scoring requires the complete paired panel.")
    snapshots = {m for m in [*RATES, "original"] if all(
        t.model == (jobs[k]["model"] if m == "original" else m) for (k, _), t in trials.items())}
    if not snapshots:
        raise ValueError("Unpaired repairer settings.")
    frozen = {}
    for (key, arm), t in trials.items():
        if len(t.log) != ROUNDS or t.arm != arm:
            raise ValueError("Both rounds must be closed for every trial.")
        audit = Trial(jobs[key], arm, t.model)
        for event in t.log:
            audit.advance(event["expression"], lambda *_: event["actual"])
        if audit.log != t.log or audit.incumbent != t.incumbent:
            raise ValueError("A trial changed after the guard decision.")
        frozen[key, arm] = (jobs[key]["task"]["id"], jobs[key]["original"], audit.incumbent)
    return frozen


def _heldout_evaluator(session):
    """Only called after _lock. Reuse the original 9 + 9 scoring contract."""
    from minimize_cases import study
    tasks = {t["id"]: t for t in study.task_list()}

    def evaluate(tid, expression):
        task = tasks[tid]
        ledgers = {l["id"]: l for l in task["ledgers"]}
        if not expression:
            return ["error"] * 18
        states = []
        for split in ("holdout-a", "holdout-b"):
            ledger = ledgers[split]
            raw, rows = _matrix(study.native_request(task, ledger, expression), session)
            states.extend(["error"] * 9 if rows is None else study.score(task, ledger, expression, raw))
        return states
    return evaluate


def final_scores(trials, session, *, jobs=None):
    frozen = _lock(trials, jobs=jobs)
    evaluate = _heldout_evaluator(session)
    by_arm = {arm: {} for arm in ARMS}
    originals, transitions = {}, {}
    for (key, arm), (tid, original, selected) in frozen.items():
        if key not in originals:
            originals[key] = evaluate(tid, original)
        before, after = originals[key], evaluate(tid, selected)
        if (len(before) != 18 or len(after) != 18 or set(before) - {"pass", "wrong"}
                or set(after) - {"pass", "wrong", "error"}):
            raise ValueError("Unexpected final score grid.")
        transitions.setdefault(key, {"before": before})[arm] = after
        by_arm[arm][key] = {
            "exact_solved": int(after.count("pass") == 18),
            "gained_cells": sum(x != "pass" and y == "pass" for x, y in zip(before, after)),
            "lost_cells": sum(x == "pass" and y != "pass" for x, y in zip(before, after)),
            "correct_cells": after.count("pass"), "errors": after.count("error")}
    totals = {a: {k: sum(r[k] for r in rows.values()) for k in next(iter(rows.values()))}
              for a, rows in by_arm.items()}
    return {"selection_sha256": digest(sorted(frozen.items())), "drafts": by_arm, "totals": totals,
            "transitions": transitions}


def reserved(instructions, text):
    # A byte-level BPE cannot emit more tokens for content than UTF-8 bytes.
    return len((instructions + text).encode()) + FRAMING


def dry_run(model=MINI, *, jobs=None):
    jobs = panel() if jobs is None else jobs
    summary = {}
    for arm in ARMS:
        row = dict(calls=0, estimated_input=0, estimated_output=0, input_limit=0, output_limit=0,
                   estimated_nusd=0, reserved_nusd=0)
        for job in jobs.values():
            trial = Trial(job, arm, model)
            for turn in range(ROUNDS):
                payload = trial.request()
                n = reserved(payload["instructions"], payload["input"])
                # Scale the archived 14-request mean by prompt bytes. Round up per call.
                expected_in = ceil((n - FRAMING) * 7694 / 28169)
                expected_out = ceil(1476 / 14)
                cap = n if not turn else INPUT_LIMIT
                pi, po = RATES[trial.model]
                row["calls"] += 1
                row["estimated_input"] += expected_in
                row["estimated_output"] += expected_out
                row["input_limit"] += cap
                row["output_limit"] += OUTPUT_LIMIT
                row["estimated_nusd"] += pi * expected_in + po * expected_out
                row["reserved_nusd"] += pi * cap + po * OUTPUT_LIMIT
                # Identity placeholder. No model call, native engine, or outcome imputation.
                trial.advance(job["original"], lambda j, expr: j["initial"])
        summary[arm] = row
    summary["total"] = {k: sum(r[k] for r in summary.values()) for k in row}
    return summary


def check_budget(model, jobs):
    quote = dry_run(model, jobs=jobs)["total"]
    if quote["reserved_nusd"] > BUDGET_NUSD:
        raise ValueError("Reservation exceeds the $0.80 ceiling. No requests allowed.")
    return quote


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["dry-run", "collect", "lock", "score", "replay"])
    parser.add_argument("--panel", choices=["commercial", "qwen"], default="commercial")
    parser.add_argument("--workspace", type=Path, default=HERE.parents[1] / "runs/cegis")
    parser.add_argument("--archive", type=Path, default=HERE / "cegis-results.zip")
    parser.add_argument("--model", choices=[*RATES, "original"], default=MINI)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.command != "dry-run":
        from cegis_study import run
        run(args)
        return
    if args.panel == "qwen":
        from cegis_qwen import jobs
        report = dry_run(args.model, jobs=jobs())
    else:
        report = dry_run(args.model)
    if args.json:
        print(compact(report))
        return
    print(f"OFFLINE | {args.model} | temperature 0 | {ROUNDS} rounds | 0 requests sent")
    print("Arm         Calls   Est. in   Est. out   Max in   Max out   Est. USD   Reserved USD")
    for arm, r in report.items():
        print(f"{arm:<11} {r['calls']:>5} {r['estimated_input']:>9} {r['estimated_output']:>10} "
              f"{r['input_limit']:>8} {r['output_limit']:>9} "
              f"{r['estimated_nusd'] / 1e9:>10.6f} {r['reserved_nusd'] / 1e9:>14.6f}")
    print("Reservation gate:", "BLOCKED" if report["total"]["reserved_nusd"] > BUDGET_NUSD else "OK",
          "| hard ceiling $0.80 | live transport is local only")
    print("Historical length projection and uncached rates. Limits include a framing allowance.")
    print("Local estimates use the same length proxy and exclude hardware cost.")


if __name__ == "__main__":
    main()

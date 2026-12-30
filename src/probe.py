"""Check DAX measures across filter contexts and controlled ledger changes."""
import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import json
import math
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED

import context_axioms as lawspec
import context_evidence
from context_axioms import CONTRACTS
from context_bounded import DATES as BOUNDED_TASKS
from context_native import make_request, read_pair, schema_contract
from context_policy import STRATEGIES
from context_risk import AXIS_FAMILIES, FAMILIES, prioritize
from context_search import PairedChecks, coverage, relation, search
from context_scenarios import legacy_pairs
from dax_input import parse_measure
from daxlab import input_hash
from lab_paths import ROOT, fresh_name
from minimize_cases import SIX_SETTINGS, load_cases, study


TASKS = ("07", "03", "01")
BUNDLE = context_evidence.BUNDLE
PILOT = BUNDLE.with_name("pilot.zip")
PILOT_SHA256 = "6cedf6e6d18c2d49570f18dfae93d2ab345f02e4aa5ed4b93555ec59a7e6236e"
DEFAULT_SEED = 1729
MODELS = {
    "medium": "GPT-5.5 medium", "low": "GPT-5.5 low", "openai-4.1-16384": "GPT-4.1",
    "openai-4.1-mini-16384": "GPT-4.1 mini", "qwen-coder-7b": "Qwen2.5-Coder-7B",
}


def original_drafts(task_ids):
    """Match each executable draft to the exact response scored on the original grid."""
    source = ROOT / "studies/cross-model/six-settings.zip"
    if hashlib.sha256(source.read_bytes()).hexdigest() != SIX_SETTINGS:
        raise ValueError("The original draft archive has changed.")
    formulas = []
    with ZipFile(source) as archive:
        rows = json.loads(archive.read("six-settings/summary.json"))["tasks"]
        for tid in task_ids:
            for lane, records in rows.items():
                row = records[tid]
                if not row["executable"]:
                    continue
                # The medium panel combines two token budgets. A task may
                # have a response under both, so the digest selects the draft.
                if lane == "medium":
                    sources = ("openai", "openai-medium-16384")
                else:
                    sources = ("openai-low-16384" if lane == "low" else lane,)
                names = [f"{s}/{tid}.json" for s in sources]
                drafts = [json.loads(archive.read(n)) for n in names if n in archive.namelist()]
                draft, = [d for d in drafts if d["record_sha256"] == row["draft_sha256"]]
                formulas.append({"task": tid, "label": MODELS[lane], "source": "draft",
                                 "expression": draft["expression"], "digest": row["draft_sha256"]})
    return formulas


def suite():
    tasks = {t["id"]: t for t in study.task_list()}
    drafts = original_drafts(TASKS)
    formulas = []
    for tid in TASKS:
        formulas.extend(f for f in drafts if f["task"] == tid)
        for kind in ("reference", "control"):
            formulas.append({"task": tid, "label": kind.title(), "source": kind,
                             "expression": tasks[tid][kind]})
    # The closing-balance example predates the Snapshots schema. Its two
    # renamed references make it a separate case in the pilot results.
    original = load_cases()["C"].template["formula"]
    translated = original.replace("Balances[Amount]", "Snapshots[Balance]").replace(
        "RELATEDTABLE(Balances)", "RELATEDTABLE(Snapshots)")
    formulas.append({"task": "01", "label": "Qwen A (mapped)", "source": "adapted",
                     "expression": translated, "original": original})
    return formulas


def historical_pair(session=None, recorded=None):
    """Replay the Cedar example with Juniper selected but no Juniper sale.

    The earlier purchase establishes buyer history. Only the later purchase
    falls within the reporting window, so both filters expose line 10.
    """
    case = load_cases()["A"]
    tables = case.template["case"]["tables"]
    data = {"rows": [r for r in case.rows if r["LineID"] in (2, 10)],
            "entities": [r["Entity"] for r in tables["E"]],
            "calendar": [r["Date"] for r in tables["D"]],
            "left": {"entities": ["Cedar"], "dates": list(case.dates)},
            "right": {"entities": ["Cedar", "Juniper"], "dates": list(case.dates)}}
    expression = case.template["formula"]
    raw = session.evaluate(make_request("07", expression, data)) if session else recorded
    pair = read_pair("07", expression, data, raw)
    if any(row["error"] or row["visible_rows"] != [10] or row["expected"] != 1 for row in pair):
        raise ValueError("The historical controls for rows 2 and 10 changed.")
    return {"case": data, "receipt": raw, "pair": pair}


def measure(candidate, seed, budget, session=None, recorded=None, *, archived=None):
    checks = PairedChecks(candidate["task"], candidate["expression"], session=session, recordings=recorded)
    result = search(checks, seed, budget=budget, archived=archived)
    return {"formula": candidate, "outcome": result, "receipts": checks.used}


def capture(seed, custom=None, budget=None):
    from minimize_native import NativeSession
    candidates = [custom] if custom else suite()
    runs = []
    with NativeSession() as session:
        for i, candidate in enumerate(candidates, 1):
            print(f"[{i}/{len(candidates)}] {candidate['task']} {candidate['label']}", flush=True)
            runs.append(measure(candidate, seed, budget, session=session))
        followup = None if custom else historical_pair(session=session)
    return {"format": 2, "seed": seed, "budget": budget, "custom": custom, "runs": runs,
            "historical": followup, "engine": session.metrics}


def verify(data):
    """Replay the saved pilot order for format 1 and recompute the priors for format 2."""
    if type(data["format"]) is not int or data["format"] not in (1, 2) or type(data["seed"]) is not int:
        raise ValueError("Unsupported context study format or seed.")
    custom = data["custom"]
    if custom is None:
        if data["budget"] is not None:
            raise ValueError("The comparison requires a complete search.")
        planned = suite()
        original = data["historical"]
        if historical_pair(recorded=original["receipt"]) != original:
            raise ValueError("Changed historical follow-up.")
    else:
        if (custom["source"] != "custom" or custom["task"] not in TASKS or data["historical"] is not None
                or type(data["budget"]) is not int or not 1 <= data["budget"] <= 9):
            raise ValueError("Invalid custom search plan.")
        planned = [custom]
    if len(planned) != len(data["runs"]):
        raise ValueError("Incomplete candidate roster.")
    receipts = [] if custom else [data["historical"]["receipt"]]
    for candidate, row in zip(planned, data["runs"], strict=True):
        if row["formula"] != candidate:
            raise ValueError("Archive source or formula mismatch.")
        archived = None
        if data["format"] == 1:
            archived = row["outcome"]["ranking"]
            if archived is None:
                raise ValueError("Missing format 1 schedule.")
        recomputed = measure(candidate, data["seed"], data["budget"], recorded=row["receipts"],
                             archived=archived)
        if input_hash(recomputed["outcome"]) != input_hash(row["outcome"]):
            raise ValueError("The search or one of its reduction certificates has changed.")
        receipts.extend(row["receipts"].values())
    stats = data["engine"]
    # The worker reopens its catalog only when the task or formula changes.
    models = [(f["task"], f["expression"]) for f in planned]
    if not custom:
        models.append(("07", load_cases()["A"].template["formula"]))
    catalogs = 1 + sum(before != after for before, after in zip(models, models[1:]))
    if (stats["engine_starts"] != 1 or stats["evaluations"] != len(receipts)
            or stats["query_batches"] != len(receipts) or stats["catalog_sessions"] != catalogs
            or not math.isfinite(stats["elapsed_seconds"]) or stats["elapsed_seconds"] < 0
            or len({r["result"]["version"] for r in receipts}) != 1):
        raise ValueError("Inconsistent paired engine inventory.")


def persist(path, data):
    verify(data)
    _write_zip(path, data)


def _output_path(path, suffix):
    if path.suffix.lower() != suffix:
        raise ValueError(f"Choose a {suffix} output file.")
    protected = (ROOT / "studies").resolve()
    # A symlink can point into studies/ or be an archive entry pointing out.
    # Replacing the link itself would change the archive in the second case.
    if path.resolve().is_relative_to(protected) or path.parent.resolve().is_relative_to(protected):
        raise ValueError("The studies/ directory is protected. Save local results under runs/ instead.")
    if path.exists() and not path.is_file():
        raise ValueError(f"Expected a file at {path}.")


@contextmanager
def _stage(path, *, replace):
    """Stage the file beside its destination so replacement stays on one filesystem.

    A hard link publishes a new capture only if the name is still free,
    even when two runs finish at the same time.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as temp:
        staged = Path(temp.name)
    try:
        yield staged
        if replace:
            staged.replace(path)
        else:
            path.hardlink_to(staged)
    finally:
        staged.unlink(missing_ok=True)


def _pack(path, data):
    body = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    with ZipFile(path, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        archive.writestr("study.json", body)
        archive.writestr("sha256.txt", hashlib.sha256(body).hexdigest())
    with ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError("Damaged archive.")


def _write_zip(path, data):
    with _stage(path, replace=False) as staged:
        _pack(staged, data)


def _integrated(path):
    if path.resolve() == BUNDLE.resolve():
        return True
    if path.resolve() == PILOT.resolve():
        return False
    with ZipFile(path) as archive:
        return "manifest.json" in archive.namelist()


def replay(path=BUNDLE, *, out=None):
    if _integrated(path):
        return context_evidence.replay(path, out=out)
    if out:
        raise ValueError("Only the integrated study has five export tables.")
    if path.resolve() == PILOT.resolve() and hashlib.sha256(path.read_bytes()).hexdigest() != PILOT_SHA256:
        raise ValueError("The bundled context study has changed.")
    data = _read_zip(path)
    verify(data)
    return data


def _read_zip(path):
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != ["sha256.txt", "study.json"]:
            raise ValueError("Unexpected context archive inventory.")
        if archive.getinfo("sha256.txt").file_size != 64 or archive.getinfo("study.json").file_size > 64 * 1024**2:
            raise ValueError("Invalid digest length or context recording larger than 64 MiB.")
        body = archive.read("study.json")
        if hashlib.sha256(body).hexdigest() != archive.read("sha256.txt").decode("ascii"):
            raise ValueError("Study digest mismatch.")
    try:
        return json.loads(body)
    except RecursionError as exc:
        raise ValueError("Context recording is too deeply nested.") from exc


def value(number):
    return "BLANK" if number is None else str(number)


def show_priors(formulas):
    """Show how the current analyzer ranks the archived formulas."""
    print("Current structural priors by formula. Scores are ordinal, 0 to 3.")
    print("Columns:", " | ".join(FAMILIES))
    groups = {}
    for f in formulas:
        ranking = prioritize(schema_contract(f["task"]), f["expression"])
        scores = {row["family"]: row["score"] for row in ranking}
        print(f"{f['task']} {f['label']:<24}", " ".join(str(scores[k]) for k in FAMILIES))
        groups.setdefault(f["source"], []).append(scores)
    for name, rows in groups.items():
        print(f"{name} (n={len(rows)})   scores 0 / 1 / 2 / 3")
        for family in FAMILIES:
            counts = [sum(row[family] == n for row in rows) for n in range(4)]
            print(f"  {family:<36}", " / ".join(map(str, counts)))


def show(data):
    if "verification" in data:
        return context_evidence.show(data)
    print("Recorded format 1 order (historical)" if data["format"] == 1 else "Schema-based order (format 2)")
    print("Task  Candidate                Paired failures    First reduced witness (left -> right)")
    for run in data["runs"]:
        f, result = run["formula"], run["outcome"]
        trials = result["trials"]
        n = sum(t["state"] == "violation" for t in trials)
        print(f"{f['task']:>4}  {f['label']:<24} {n}/{len(trials)}", end="")
        witness = result["witness"]
        if witness:
            left, right = witness["result"]["pair"]
            count = len(witness["case"]["rows"])
            print(f"             {witness['rule']}: {value(left['actual'])} -> {value(right['actual'])}"
                  f" (reference {value(left['expected'])} both), {count} row{'s' if count != 1 else ''}")
        else:
            errors = sum(t["state"] == "execution_error" for t in trials)
            wrong = sum(t["state"] == "same_wrong_value" for t in trials)
            print(f"             No violation. Same wrong value: {wrong}. Execution errors: {errors}.")
    if data["historical"]:
        pair = data["historical"]["pair"]
        print("Historical two-row check (separate): Cedar", value(pair[0]["actual"]),
              "-> Cedar + Juniper", value(pair[1]["actual"]), "(reference 1 both)")
        results = [r["outcome"] for r in data["runs"] if r["formula"]["source"] == "draft"]
        for limit in (1, 3, 6, 9):
            scores = [coverage(r, limit) for r in results]
            print(f"{limit} pair{'s' if limit != 1 else ''}, {len(scores)} original drafts: "
                  f"priority {sum(s['priority'] for s in scores)}, fixed {sum(s['catalog'] for s in scores)}, "
                  f"uniform expectation {sum(s['uniform'] for s in scores):.2f}")
    else:
        result = data["runs"][0]["outcome"]
        if result["witness"]:
            print(json.dumps(result["witness"]["case"], ensure_ascii=False, indent=2))
    engine = data["engine"]
    print(f"Recorded {engine['evaluations']} paired queries, {engine['engine_starts']} engine start,"
          f" {engine['elapsed_seconds']:.2f}s including reduction.")


def deletion_note(witness, item):
    case, trace, rule = witness["case"], witness["trace"], witness["rule"]
    removed = item["removed"]
    reason = trace["evaluations"][item["evaluation"]]["verdict"]["reason"]
    if reason != "contract_precondition_lost":
        return reason.replace("_", " ").capitalize()
    axis, member = removed.split(" ", 1)
    if axis == "row":
        if len(case["rows"]) == 1:
            return "No balance snapshot would remain." if rule == "idle_date" else "No transactions would remain."
        row = witness["initial"]["rows"][int(member) - 1]
        if rule == "empty_entity" and len(case["rows"]) == 2:
            if row["SaleDate"] < min(case["left"]["dates"]):
                return "The buyer would have no purchase before the reporting period."
            return "The buyer would have no purchase in the selected period."
        if rule == "repeat_buyer":
            return "The same qualifying buyer must appear in both the original and the added sales."
        if rule == "staggered_balance":
            return "The comparison needs both a prior balance and a later zero."
        return "The remaining facts no longer meet the rule."
    if member not in case["left"][axis]:
        return "Both selections would be identical."
    if len(case["left"][axis]) == 1:
        return "The original selection would be empty."
    return "The selected facts no longer meet the rule."


def render_report(data):
    """Render the integrated study or the older paired pilot from its replay results."""
    if "verification" in data:
        from context_lab import render
        return render(data)
    entries = []
    if data["historical"]:
        historical = data["historical"]
        entries.append({"label": "Cedar follow-up · GPT-4.1 mini", "task": "07",
                        "expression": load_cases()["A"].template["formula"], "ranking": [],
                        "note": "Separate follow-up on the published ledger. Both totals use the same two facts. "
                                "Only line 10 is in the reporting period.",
                        "checks": [{"case": historical["case"], "pair": historical["pair"],
                                    "state": relation(historical["pair"]), "rule": "empty_entity",
                                    "label": "Rows 2 and 10 · historical check"}]})
    for run in data["runs"]:
        formula, result = run["formula"], run["outcome"]
        catalog = legacy_pairs(formula["task"], data["seed"])
        checks = []
        witness = result["witness"]
        if witness:
            trace = witness["trace"]
            caption = (f"{len(witness['initial']['rows'])} → {len(witness['case']['rows'])} facts. "
                       f"{len(trace['initial'])} → {len(trace['minimal'])} facts and selection members combined.")
            items = [[d["removed"], deletion_note(witness, d)] for d in trace["certificate"]]
            checks.append({"case": witness["case"], "pair": witness["result"]["pair"],
                           "label": "Reduced counterexample", "state": "violation", "rule": witness["rule"],
                           "proof": {"caption": caption, "items": items}})
        for i, trial in enumerate(result["trials"], 1):
            rule, case = catalog[trial["index"]]
            label = f"{i} · {rule.replace('_', ' ')} · {trial['state'].replace('_', ' ')}"
            checks.append({"label": label, "case": case, "pair": trial["pair"],
                           "state": trial["state"], "rule": rule})
        n = sum(t["state"] == "violation" for t in result["trials"])
        note = (f"{n} of {len(result['trials'])} generated pairs violated the rule. "
                f"{result['reduction_calls']} additional native queries for reduction.")
        entries.append({**formula, "ranking": result["ranking"], "checks": checks, "note": note})
    receipt = next(iter(data["runs"][0]["receipts"].values()))
    record = {"version": receipt["result"]["version"], "measures": entries,
              "footer": f"Seed {data['seed']} · {data['engine']['evaluations']} paired queries. "
                        "A finite search can miss errors. Model outputs are recorded, including BLANKs."}
    template = ROOT / "src/web_assets/context_report.html"
    # A submitted formula may contain a closing script tag or other arbitrary HTML.
    safe = json.dumps(record, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return template.read_text(encoding="utf-8").replace("__CONTEXT_RECORD__", safe)


CUSTOM_FORMAT = "dax-custom-search-v2"
EXTERNAL_V1 = "dax-schema-probe-v1"
EXTERNAL_FORMAT = "dax-schema-probe-v2"
GENERATORS = {"baseline": "baseline-v2", "conditioned": "conditioned-v1"}
SCHEMA_BYTES = 32 * 1024


def parse_schema(text):
    """Decode the same strict JSON dialect in Studio and at the command line."""
    def object_pairs(items):
        fields = dict(items)
        if len(fields) != len(items):
            raise ValueError("Duplicate JSON key in schema.")
        return fields

    def reject(token):
        raise ValueError("Non-finite schema value.")

    if not isinstance(text, str) or len(text.encode("utf8")) > SCHEMA_BYTES:
        raise ValueError("Supply a schema JSON object of at most 32 KiB.")
    try:
        obj = json.loads(text, object_pairs_hook=object_pairs, parse_constant=reject)
    except RecursionError as exc:
        raise ValueError("Schema JSON is too deeply nested.") from exc
    if not isinstance(obj, dict):
        raise ValueError("Expected a schema JSON object.")
    return obj


def _check_formula(text):
    if (not isinstance(text, str) or not text.strip() or "\x00" in text
            or len(text.encode("utf-16-le")) > 2 * 65536):
        raise ValueError("Enter a DAX measure or expression up to 65,536 UTF-16 code units.")


def probe_plan(*, expression, **options):
    """Parse the measure header once at the input boundary.

    The body of Flag = [X] = 0 starts with another apparent assignment.
    Parsing it a second time on replay would discard the comparison.
    """
    _check_formula(expression)
    name, body = parse_measure(expression)
    return _validated_plan(expression=body, measure_name=name, **options)


def _validated_plan(*, task=None, schema=None, expression, measure_name=None, budget=5,
                    seed=0, strategy="adaptive", bounded=None, generator=None):
    """Check the plan before Studio allocates a worker or the CLI opens a catalog."""
    if (task is None) == (schema is None):
        raise ValueError("Choose exactly one built-in task or external schema.")
    _check_formula(expression)
    if type(seed) is not int or strategy not in STRATEGIES:
        raise ValueError("Provide a known policy and an integer seed.")
    if type(budget) is not int or not 1 <= budget <= 72:
        raise ValueError("Use a search budget of 1 to 72.")
    if bounded is not None and (type(bounded) is not int or bounded not in (1, 2, 3)
                                or task is None or task not in BOUNDED_TASKS):
        raise ValueError("Bounded domains are defined only for 01, 03, 04 and 07 with 1 to 3 rows.")
    plan = dict(task=task, expression=expression, seed=seed, strategy=strategy,
                budget=budget, bounded=bounded)
    if generator is not None:
        if schema is None or generator not in GENERATORS.values():
            raise ValueError("Choose a supported generator for an external schema.")
        plan["generator"] = generator
    if measure_name is not None:
        if not isinstance(measure_name, str) or not measure_name.strip() or not measure_name.isprintable():
            raise ValueError("Use a nonempty, single-line measure name.")
        plan["measure_name"] = measure_name
    if schema is not None:
        from probe_schema import contract
        if len(json.dumps(schema, ensure_ascii=False, separators=(",", ":")).encode()) > SCHEMA_BYTES:
            raise ValueError("The schema exceeds 32 KiB.")
        contract(schema)
        plan["schema"] = schema
    elif not isinstance(task, str) or task not in CONTRACTS:
        raise ValueError("Unknown built-in task.")
    elif budget > 60:
        from context_scenarios import scenarios
        if budget > len(scenarios(task, DEFAULT_SEED)):
            raise ValueError("The budget exceeds this task's probe pool.")
    return plan


def plan_risks(plan):
    if "schema" in plan:
        from probe_schema import contract
        model = contract(plan["schema"])
    else:
        model = schema_contract(plan["task"])
    return prioritize(model, plan["expression"], AXIS_FAMILIES)


def _external(plan, evaluate, progress, version):
    from context_external import run
    plan = _validated_plan(**plan)
    ranking = plan_risks(plan)
    if progress:
        _show_risks(ranking)
    result = run(plan, evaluate, legacy_calendar=version == EXTERNAL_V1)
    return dict(result, format=version, plan=plan, ranking=ranking, receipts=evaluate.used)


def _live(plan, *, progress=False):
    from axiom_study import Receipts
    from minimize_native import NativeSession
    version = EXTERNAL_FORMAT if "schema" in plan else CUSTOM_FORMAT
    # Only new recordings get the current default. A missing generator in an
    # archived v1/v2 plan identifies the exact historical pool and result shape.
    if "schema" in plan and "generator" not in plan:
        plan = dict(plan, generator=GENERATORS["conditioned"])
    elif "schema" not in plan:
        plan = dict(plan, diagnostics="inputs-v1")
    with NativeSession() as session:
        data = _custom(plan, Receipts(session=session), progress=progress, version=version)
    _verify_custom(data)
    return data


def _save_custom(data, *, out=None, html=None):
    """Stage both exports so a rendering error leaves the previous ZIP intact.

    Each rename is atomic. A failure during the second rename can still
    leave the two files from different runs.
    """
    with ExitStack() as stack:
        if out:
            _output_path(out, ".zip")
            _pack(stack.enter_context(_stage(out, replace=True)), data)
        if html:
            from probe_report import render
            _output_path(html, ".html")
            staged = stack.enter_context(_stage(html, replace=True))
            staged.write_text(render(data), encoding="utf-8", newline="\n")


def execute_plan(plan, output):
    """Keep the formula and model in the job files while Studio polls a short status record."""
    plan = _validated_plan(**plan)
    output.mkdir(parents=True, exist_ok=False)
    data = _live(plan)
    _save_custom(data, out=output / "evidence.zip", html=output / "report.html")
    reduced = data["reduction"]
    errors = (any(s["state"] == "runtime_error" for s in data["steps"])
              or (data["scope"] and data["scope"]["counts"]["errors"]))
    summary = dict(status="violation" if reduced else "runtime_error" if errors else "no_violation",
                   axiom=reduced["case"]["axiom"] if reduced else None,
                   steps=len(data["steps"]), checks=len(reduced["trace"]["certificate"]) if reduced else 0)
    if "schema" in plan:
        summary["evaluated"] = sum(s["state"] in ("metamorphic_violation", "self_consistent")
                                   for s in data["steps"])
        summary["errors"] = sum(s["state"] == "runtime_error" for s in data["steps"])
    if q := data.get("quality"):
        summary["quality"] = dict(level=q["level"], reasons=q["reasons"][:1])
    return summary


def _custom(plan, evaluate, *, progress=False, version=CUSTOM_FORMAT):
    """Rebuild both the search and the deletion proof from candidate observations."""
    if version in (EXTERNAL_FORMAT, EXTERNAL_V1) and isinstance(plan.get("schema"), dict):
        return _external(plan, evaluate, progress, version)
    if "schema" in plan:
        raise ValueError("Expected a versioned external schema plan.")
    if version == CUSTOM_FORMAT:
        from context_search import search_candidate
        from bounded_native import audit_scope
        families = AXIS_FAMILIES
    elif version == "dax-custom-search-v1":
        from custom_v1 import search_candidate, audit_scope
        families = FAMILIES
        if plan["bounded"] is not None and plan["task"] not in ("03", "07"):
            raise ValueError("Legacy bounded checks supported 03 and 07 only.")
    else:
        raise ValueError("Expected a custom search archive.")
    tid, expression = plan["task"], plan["expression"]
    bound = plan["bounded"]
    if bound is not None and (type(bound) is not int or bound not in (1, 2, 3) or tid not in BOUNDED_TASKS):
        raise ValueError("Bounded checks support tasks 01, 03, 04 and 07 with 1 to 3 rows.")
    ranking = prioritize(schema_contract(tid), expression, families)
    if progress:
        _show_risks(ranking)
    steps, case, scope, reduced = [], None, None, None
    for event in search_candidate(tid, expression, evaluate, strategy=plan["strategy"],
                                  seed=plan["seed"], budget=plan["budget"], pool_seed=DEFAULT_SEED):
        steps.append({k: v for k, v in event.items() if k != "case"})
        if event["state"] == "metamorphic_violation":
            case = event["case"]
            break
    if case is None and bound is not None:
        if progress:
            print(f"Checking canonical representatives with up to {bound} rows...", flush=True)
        scope = audit_scope(tid, expression, evaluate, m=bound, calibrate=False)
        if scope["status"] == "violation":
            case = scope["case"]
            if case is None:
                raise ValueError("Missing bounded witness.")
    if case is not None:
        from context_reduce import minimize_context
        if progress:
            print(f"Reducing {case['axiom']}...", flush=True)
        reduced = minimize_context(tid, expression, case, evaluate, calibrate=False)
    data = {"format": version, "plan": plan, "ranking": ranking, "steps": steps,
            "scope": scope, "reduction": reduced, "receipts": evaluate.used}
    if version == CUSTOM_FORMAT and plan.get("diagnostics") == "inputs-v1":
        from context_scenarios import scenarios
        from probe_quality import fixed_inputs
        data["quality"] = fixed_inputs(tid, expression, scenarios(tid, DEFAULT_SEED), steps)
    return data


def _verify_custom(data):
    from axiom_study import Receipts
    replayed = _custom(data["plan"], Receipts(recorded=data["receipts"]), version=data["format"])
    if input_hash(replayed) != input_hash(data):
        raise ValueError("Custom search order, receipts or certificate changed.")


def replay_custom(path):
    """A saved report is reproducible only if its observations yield the same proof."""
    data = _read_zip(path)
    _verify_custom(data)
    return data


def _show_risks(ranking):
    print("Candidate-only search. Structural risk scores range from 0 to 3.")
    for item in ranking:
        if item["score"]:
            print(f"  {item['score']}  {item['family']}  {item['reasons'][0]}")
    if not any(item["score"] for item in ranking):
        print("  No static signals. Context checks still apply.")


def _explain(row):
    name = row["axiom"]
    if name in lawspec.PAIRS:
        return {
            lawspec.IRRELEVANT: "An excluded row cannot change the result, even between zero and BLANK.",
            lawspec.DUPLICATE: "Another purchase by an already counted buyer cannot change the distinct count.",
            lawspec.SPLIT: "Splitting a line on the same day preserves revenue and the number of trading days.",
            lawspec.CUTOFF: "The orders open at the same cutoff must have the same count.",
            lawspec.IDLE: "Adding a member with no facts or reports must preserve the value, including BLANK.",
        }[name]
    if any(c["actual"] is None for c in row["cells"]):
        return "This partition requires three numbers, but the measure returned BLANK."
    if name == lawspec.WEIGHTED:
        a, b = row["weights"]
        return f"The union must equal the weighted mean of A and B with weights {a} and {b}."
    return {
        lawspec.ADD: "The union must equal A + B for these disjoint parts.",
        lawspec.COUNT: "Counts must be nonnegative integers with max(A, B) <= union <= A + B.",
        lawspec.BOUNDS: "The combined result must lie between A and B.",
        lawspec.PEAK: "The peak across both periods must equal the larger of A and B.",
        lawspec.UPPER: "The combined peak cannot exceed the sum of the two peaks.",
    }[name]


def _show_counterexample(reduced, dimensions=("E", "D")):
    case, row = reduced["case"], reduced["after"]
    trace = reduced["trace"]
    axis = f"@{row['axis']}" if row.get("axis") else ""
    print(f"1-minimal counterexample for {case['axiom']}{axis} "
          f"({len(trace['certificate'])} single deletions checked)")
    for name, records in case["tables"].items():
        if name in dimensions:
            continue
        other = case.get("right_tables", case["tables"])[name]
        versions = [(name, records)] if records == other else [(f"{name} (left)", records),
                                                               (f"{name} (right)", other)]
        for title, rows in versions:
            print(f"  {title} ({len(rows)} rows)")
            if rows:
                print("    " + " | ".join(rows[0]))
                for record in rows:
                    print("    " + " | ".join(value(record[k]) for k in rows[0]))
    if "groups" in case:
        for cell in row["cells"]:
            print(f"  {cell['shape']} -> {value(cell['actual'])}   visible {cell['visible_by_table']}")
            for i, (table, col) in enumerate(cell["fields"]):
                print(f"    {table}[{col}]  ISINSCOPE={cell['scope'][i]}  "
                      f"HASONEVALUE={cell['one'][i]}  rolled={cell['rolled'][i]}")
        print("The two views have the same effective members and fact rows but different values.")
        return
    sides = ("a", "b", "union") if "union" in case else ("left", "right")
    for side, cell in zip(sides, row["cells"], strict=True):
        pick = case[side]
        print(f"  {side.upper():5}  {', '.join(pick['entities'])}  {', '.join(pick['dates'])}"
              f"  -> {value(cell['actual'])}")
    print(_explain(row))


def _show_custom(data):
    if name := data["plan"].get("measure_name"):
        print(f"Measure: {name!r}")
    steps, scope = data["steps"], data["scope"]
    errors = sum(s["state"] == "runtime_error" for s in steps)
    print(f"Completed search probes = {len(steps)}, runtime errors = {errors}, "
          f"recorded native requests = {len(data['receipts'])}.")
    if measures := data["plan"].get("schema", {}).get("measures"):
        print("Native model measures  " + ", ".join(f"{m['table']}[{m['name']}]" for m in measures))
    if data.get("shape_version"):
        paired = [step for step in steps if "groups" in step]
        print(f"Matrix comparisons = {len(paired)}. Grouping tests require explicit query_axioms.")
        for step in paired:
            print(f"  {step['cells'][1]['shape']}  {step['axiom']}  {step['state']}")
    if scope:
        counts = scope["counts"]
        print(f"Bounded {scope['status']} on canonical representatives only "
              f"({counts['ledgers']} ledgers, {counts['selections']} selections, {counts['laws']} law checks).")
        if scope["certificate"]:
            cert = scope["certificate"]
            print(f"Verified bound: {cert['scope']['max_rows']} rows. Tabular {cert['version']}.")
            print(f"Receipt digest: {cert['receipts_sha256']}")
        if counts["errors"]:
            print(f"Runtime errors in {counts['errors']} bounded cells. No pass certificate.")
    if data["reduction"]:
        dimensions = ("E", "D")
        if "schema" in data["plan"]:
            from probe_schema import contract
            dimensions = [t for t, _ in contract(data["plan"]["schema"])["axes"]]
        _show_counterexample(data["reduction"], dimensions)
    elif errors or (scope and scope["counts"]["errors"]):
        print("Execution errors prevented a complete comparison.")
    else:
        print("No violation observed in the checked cases.")
        print("Self-consistency alone does not establish that a formula computes the intended measure.")
    if q := data.get("quality"):
        from probe_report import quality_lines
        for line in quality_lines(q):
            print(line)


def budget_search(args, parser):
    if args.generator and not args.schema:
        parser.error("--generator requires --schema. Replay uses the recorded generator.")
    if args.task or args.schema or args.replay_custom:
        if args.report or args.traces or args.check:
            parser.error("Study output options do not apply to a custom search.")
        if args.schema and not args.out and not args.html:
            base = fresh_name("schema-probe")
            args.out, args.html = base.with_suffix(".zip"), base.with_suffix(".html")
        inputs = {p.resolve() for p in (args.schema, args.formula, args.replay_custom) if p}
        for target, suffix in ((args.out, ".zip"), (args.html, ".html")):
            if target:
                _output_path(target, suffix)
                if target.resolve() in inputs:
                    parser.error("Choose a separate output file to keep your input intact.")
        if args.replay_custom:
            if any(v is not None for v in (args.formula, args.seed, args.budget, args.strategy,
                                            args.bounded, args.out)):
                parser.error("A custom replay uses only the recorded plan.")
            data = replay_custom(args.replay_custom)
            _show_risks(data["ranking"])
        else:
            if not args.formula:
                parser.error("Provide --formula with --task or --schema.")
            if args.schema and args.schema.stat().st_size > SCHEMA_BYTES:
                parser.error("The schema file exceeds 32 KiB.")
            if args.formula.stat().st_size > 4 * 65536:
                parser.error("The measure file is too large.")
            schema = parse_schema(args.schema.read_text("utf-8-sig")) if args.schema else None
            plan = probe_plan(task=args.task, schema=schema, expression=args.formula.read_text("utf-8-sig"),
                              seed=args.seed if args.seed is not None else 0, strategy=args.strategy or "adaptive",
                              budget=args.budget or 5, bounded=args.bounded, generator=GENERATORS.get(args.generator))
            data = _live(plan, progress=True)
        _save_custom(data, out=args.out, html=args.html)
        if args.out:
            print(f"Saved the formula and evidence in {args.out}")
        _show_custom(data)
        if args.html:
            print(args.html)
        return
    if args.html:
        parser.error("--html requires --task, --schema or --replay-custom.")
    if any(v is not None for v in (args.formula, args.strategy, args.seed, args.budget,
                                    args.bounded, args.out)):
        parser.error("Study seeds and budgets are fixed. Use --task and --formula for a live candidate.")
    import search_report
    import search_study
    for target, suffix in ((args.report, ".md"), (args.traces, ".json")):
        if target and (target.exists() or target.suffix.lower() != suffix):
            parser.error(f"Choose a fresh {suffix} path.")
    if args.check and (args.archive or args.capture):
        parser.error("--check compares the bundled study only.")
    source = args.capture or args.archive or search_study.BUNDLE
    run = search_study.capture(source) if args.capture else search_study.replay(source)
    result = search_study.experiment(*run)
    text = search_report.render(result)
    if args.check and text != search_report.REPORT.read_text("utf-8"):
        raise ValueError("The checked-in budget report has changed.")
    for target in (args.report, args.traces):
        if target:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8", newline="\n") as f:
                if target == args.report:
                    f.write(text)
                else:
                    json.dump(result, f, ensure_ascii=False, allow_nan=False)
            print(target)
    search_report.show(result)


def _new_file(path, suffix):
    _output_path(path, suffix)
    if path.exists():
        raise ValueError(f"{path} already exists. Choose another name to keep your edits.")


def _model_input(args):
    from pbi_import import MAX_MODEL_BYTES
    from model_fidelity import import_model
    import model_audit
    path = args.from_model
    with path.open("rb") as stream:
        data = stream.read(MAX_MODEL_BYTES + 1)
    result = import_model(data, path.name)
    measures, schema = result["measures"], result["schema"]
    summary = model_audit.inventory(result)
    if args.audit_model:
        from minimize_native import NativeSession
        _new_file(args.audit_model, ".zip")
        rules = parse_schema(args.rules.read_text(encoding="utf-8-sig")) if args.rules else {}
        model_audit.check_rules(result, rules)
        with NativeSession() as session:
            recording = model_audit.capture(data, path.name, rules, session)
        summary = model_audit.replay(recording)
        _write_zip(args.audit_model, recording)
    if args.model_report:
        with _stage(args.model_report, replace=False) as tmp:
            tmp.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.extract_measure is None:
        if args.init_schema and not schema:
            raise ValueError("Unsupported star. " + " ".join(result["warnings"]))
        for warning in result["warnings"]:
            print(warning, file=sys.stderr)
        for line in model_audit.describe(summary):
            print(line)
        if not measures:
            print("No DAX measures found.")
        return schema, None
    matches = [m for m in measures if m["name"].casefold() == args.extract_measure.casefold()]
    if len(matches) != 1:
        raise ValueError("Choose one unambiguous measure name from --list-measures.")
    item = matches[0]
    if not item["expression"]:
        raise ValueError("Unsupported measure without a DAX expression.")
    detail = next(m for m in summary["measures"] if m["name"] == item["name"])
    for line in model_audit.describe(dict(summary, measures=[detail])):
        print(line, file=sys.stderr)
    if item["schema"]:
        schema = item["schema"]
    elif args.init_schema:
        # Older template exports use CALENDARAUTO. They can still supply an
        # editable draft but the source table expression cannot be reproduced.
        calendar = schema and schema["axes"]["date"][0]
        if (not schema or item["dependencies"] or
                any(reason not in (f"calculated_table: {calendar}",
                                   f"calculated_column: {calendar}[{schema['axes']['date'][1]}]")
                    for reason in item["issues"])):
            raise ValueError("Unsupported dependency closure. Extract text without --init-schema.")
        print("Unsupported calculated calendar. Exporting only a synthetic draft, not a reconstruction.",
              file=sys.stderr)
    return schema, item["definition"]


def init_schema(args):
    from probe_schema import contract
    from probe_templates import from_csv, templates
    path = args.init_schema
    if args.replay_model:
        if any((path, args.from_model, args.from_csv, args.rules, args.measure_out, args.model_report)):
            raise ValueError("Use --replay-model by itself.")
        from model_audit import describe, replay as replay_model
        for line in describe(replay_model(_read_zip(args.replay_model))):
            print(line)
        return
    if args.rules and not args.audit_model:
        raise ValueError("--rules requires --audit-model.")
    if args.audit_model and path:
        raise ValueError("Use --audit-model separately from --init-schema.")
    if args.model_report or args.audit_model:
        if not args.from_model:
            raise ValueError("Supply --from-model to inspect model dependencies.")
        if args.model_report:
            _new_file(args.model_report, ".json")
            if path and path.resolve() == args.model_report.resolve():
                raise ValueError("Choose distinct schema and model report files.")
    if args.from_model is None and (args.list_measures or args.extract_measure is not None):
        raise ValueError("Supply --from-model with a .pbit or .bim file to read measures.")
    if args.measure_out and args.extract_measure is None:
        raise ValueError("--measure-out requires --extract-measure NAME.")
    if not path and not (args.list_measures or args.extract_measure is not None or args.audit_model or args.model_report):
        raise ValueError("Choose --init-schema MODEL.json, --list-measures or --extract-measure NAME.")
    if path:
        _new_file(path, ".json")
    if args.measure_out:
        _new_file(args.measure_out, ".dax")
    definition = None
    if args.from_model:
        spec, definition = _model_input(args)
    elif args.from_csv:
        spec = from_csv(args.from_csv)
    else:
        template = next(t for t in templates() if t["id"] == args.template)
        spec = template["schema"]
    with ExitStack() as stack:
        if path:
            body = json.dumps(spec, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
            if len(body.encode()) > SCHEMA_BYTES:
                body = json.dumps(spec, ensure_ascii=False, separators=(",", ":")) + "\n"
            model = contract(parse_schema(body))
            staged = stack.enter_context(_stage(path, replace=False))
            staged.write_text(body, encoding="utf-8", newline="\n")
        if args.measure_out:
            staged = stack.enter_context(_stage(args.measure_out, replace=False))
            staged.write_text(definition + "\n", encoding="utf-8", newline="\n")
    if definition and not args.measure_out:
        print(definition)
    if not path:
        return
    log = sys.stderr if definition and not args.measure_out else sys.stdout
    print(f"Created {path}. Review the keys, active dates, synthetic domains and laws before testing.", file=log)
    if args.from_csv:
        for table, key in spec["keys"].items():
            active = [link["fromColumn"] for link in model["relationships"]
                      if link["fromTable"] == table and link["active"]]
            print(f"  {table}  |  row key {key}  |  active filters {', '.join(active)}")
        print("CSV samples inform types and domains. Check generated fields and replace status codes as needed.")
    elif not args.from_model:
        print(f"Example for {template['title']} (save as measure.dax):\n{template['formula']}")
    formula = f'"{args.measure_out}"' if args.measure_out else 'measure.dax'
    print(f'python lab.py probe --schema "{path}" --formula {formula}', file=log)


def main():
    from cli_help import PROBE_HELP
    parser = argparse.ArgumentParser(
        description=PROBE_HELP, prog="lab.py probe", usage="%(prog)s [options or command]",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", help=argparse.SUPPRESS)
    init = sub.add_parser("init", description="Create an editable JSON model. No Power BI installation needed.")
    init.add_argument("--init-schema", type=Path, metavar="MODEL.json",
                      help="Write a new model without replacing an existing schema")
    source = init.add_mutually_exclusive_group()
    source.add_argument("--template", choices=("retail", "support", "inventory"), default="retail",
                        help="Starter model (default retail)")
    source.add_argument("--from-csv", nargs="+", metavar="Table=path.csv",
                        help="Infer a draft from up to four CSV fact tables (first 100 rows each)")
    source.add_argument("--from-model", type=Path, metavar="FILE",
                        help="Import a .pbit template or a .bim Tabular model")
    measures = init.add_mutually_exclusive_group()
    measures.add_argument("--list-measures", action="store_true",
                          help="Inspect dependencies, relationships and unsupported targets offline")
    measures.add_argument("--audit-model", type=Path, metavar="RUN.zip",
                          help="Run synthetic native comparisons for reconstructable measures and record them")
    measures.add_argument("--replay-model", type=Path, metavar="RUN.zip",
                          help="Replay a model audit offline")
    init.add_argument("--model-report", type=Path, metavar="GRAPH.json",
                      help="Save the dependency graph and fidelity counts")
    init.add_argument("--rules", type=Path, metavar="RULES.json",
                      help="For --audit-model only, map opted-in measure names to grouping_invariance")
    measures.add_argument("--extract-measure", metavar="NAME",
                          help="Print one measure definition by name or save it with --measure-out")
    init.add_argument("--measure-out", type=Path, metavar="FILE.dax",
                      help="Create a new UTF-8 file for the extracted definition")
    certificates = sub.add_parser("verify", help="Rebuild the integrated study or verify a separate proof pair")
    action = certificates.add_mutually_exclusive_group()
    action.add_argument("--capture", type=Path, help="Run a new native verification and write a fresh ZIP")
    action.add_argument("--archive", type=Path, help="Replay another verification archive offline")
    seal = sub.add_parser("seal", help="Recapture all three native studies and verify one fresh ZIP")
    seal.add_argument("--out", type=Path, required=True)
    budgets = sub.add_parser("search", help="Replay the four scheduling policies or search a local measure",
                             usage="%(prog)s [--task ID | --schema MODEL.json] --formula FILE [options]")
    source = budgets.add_mutually_exclusive_group()
    source.add_argument("--capture", type=Path, help="Capture the 55 formulas in one new session")
    source.add_argument("--archive", type=Path, help="Replay an alternate native archive")
    source.add_argument("--task", choices=sorted(CONTRACTS), help="Run a candidate without a reference")
    source.add_argument("--schema", type=Path, help="External JSON model with user-declared axioms")
    budgets.add_argument("--html", type=Path, help="Export a standalone interactive probe report")
    source.add_argument("--replay-custom", type=Path, help="Verify a local custom search ZIP offline")
    budgets.add_argument("--bounded", nargs="?", type=int, choices=(1, 2, 3), const=2, metavar="M",
                         help="After a miss, check canonical ledgers up to M rows (01/03/04/07, default 2)")
    budgets.add_argument("--out", type=Path, help="Save or replace a local ZIP with the measure and results")
    budgets.add_argument("--formula", type=Path, help="UTF-8 file with a measure definition or bare expression")
    budgets.add_argument("--strategy", choices=STRATEGIES, help="Live policy (default adaptive)")
    budgets.add_argument("--generator", choices=tuple(GENERATORS),
                         help="External schemas only. Target known filters (conditioned, default) or sample the original pool (baseline).")
    budgets.add_argument("--seed", type=int, help="Live order seed (default 0)")
    budgets.add_argument("--budget", type=int, choices=range(1, 73), metavar="K", help="Live probe limit (default 5)")
    budgets.add_argument("--report", type=Path, help="Write the budget tables to a fresh Markdown file")
    budgets.add_argument("--traces", type=Path, help="Write all policy trajectories to a fresh JSON file")
    budgets.add_argument("--check", action="store_true", help="Verify the committed budget report")
    pool = sub.add_parser("pool", help="Verify the unranked ten-indicator scenario pool")
    mode = pool.add_mutually_exclusive_group()
    mode.add_argument("--capture", type=Path, help="Evaluate the entire pool in one private Tabular session")
    mode.add_argument("--archive", type=Path, help="Replay an alternate pool recording offline")
    pool.add_argument("--seed", type=int, help=f"Generation seed for --capture (default {DEFAULT_SEED})")
    laws = sub.add_parser("axioms", help="Verify the native pair and partition contracts for ten indicators")
    modes = laws.add_mutually_exclusive_group()
    modes.add_argument("--capture", type=Path, help="Run native calibration and save to a new ZIP")
    modes.add_argument("--archive", type=Path, help="Replay an alternate axiom recording offline")
    modes.add_argument("--task", choices=sorted(CONTRACTS), help="Check a local expression without references")
    laws.add_argument("--formula", type=Path, help="Local UTF-8 DAX expression for --task")
    priors = sub.add_parser("priors", help="Print static family scores without running any DAX")
    priors.add_argument("--all-drafts", action="store_true",
                        help="Score all executable originals from the ten-indicator archive")
    offline = sub.add_parser("replay", help="Verify the archived study without Power BI (default)")
    offline.add_argument("--archive", type=Path, default=BUNDLE)
    offline.add_argument("--out", type=Path, help="Export the five recomputed JSON tables to a new directory")
    live = sub.add_parser("capture", help="Run the historical nine-pair search in a private Power BI session")
    live.add_argument("--task", choices=TASKS)
    live.add_argument("--formula", type=Path, help="UTF-8 file with one measure or expression")
    live.add_argument("--seed", type=int, default=DEFAULT_SEED)
    live.add_argument("--budget", type=int, choices=range(1, 10), help="Custom formula search budget in pairs")
    live.add_argument("--out", type=Path, help="New ZIP file under a writable directory")
    offline.add_argument("--html", type=Path, help="Write or replace a self-contained local report")
    live.add_argument("--html", type=Path, help="Write a new self-contained report")
    argv = sys.argv[1:]
    if argv and argv[0].startswith("--"):
        flags = {item.split("=")[0] for item in argv}
        if flags & {"--init-schema", "--template", "--from-csv", "--from-model",
                    "--list-measures", "--extract-measure", "--measure-out", "--audit-model",
                    "--model-report", "--replay-model", "--rules"}:
            argv.insert(0, "init")
        elif flags & {"--task", "--schema", "--formula", "--replay-custom"}:
            argv.insert(0, "search")
    args = parser.parse_args(argv)
    report = getattr(args, "html", None)
    try:
        if args.action == "init":
            return init_schema(args)
        if report and args.action in ("replay", "capture"):
            _output_path(report, ".html")
            if args.action == "capture" and report.exists():
                parser.error("Choose a new HTML path for a historical capture.")
            if args.action == "replay" and report.resolve() == args.archive.resolve():
                parser.error("Choose a report path separate from the input archive.")
        if args.action == "seal":
            context_evidence.show(context_evidence.capture(args.out))
            print(args.out, hashlib.sha256(args.out.read_bytes()).hexdigest())
            return
        if args.action == "verify":
            import verification_study
            if args.capture:
                data = verification_study.capture(args.capture)
            elif args.archive is None or _integrated(args.archive):
                return context_evidence.show(context_evidence.replay(args.archive or BUNDLE))
            else:
                data = verification_study.replay(args.archive)
            verification_study.show(data)
            return
        if args.action == "search":
            return budget_search(args, parser)
        if args.action == "pool":
            import pool_study
            if args.seed is not None and not args.capture:
                parser.error("Use --seed with --capture. Replay reads the recorded seed.")
            path = args.capture or args.archive or pool_study.BUNDLE
            seed = DEFAULT_SEED if args.seed is None else args.seed
            data = pool_study.capture(path, seed) if args.capture else pool_study.replay(path)
            pool_study.show(data)
            print(path)
            return
        if args.action == "axioms":
            import axiom_study
            if bool(args.task) != bool(args.formula):
                parser.error("Use --task and --formula together for an uncalibrated check.")
            if args.task:
                from minimize_native import NativeSession
                _, expression = parse_measure(args.formula.read_text("utf-8-sig"))
                with NativeSession() as session:
                    rows = axiom_study.custom(args.task, expression, axiom_study.Receipts(session=session))
                print("Candidate only. Self-consistency does not establish accuracy.")
                for row in rows:
                    outcomes = ["ERROR" if c["error"] else value(c["actual"]) for c in row["cells"]]
                    print(row["source"], row["axiom"], row["state"], " / ".join(outcomes))
            else:
                path = args.capture or args.archive or axiom_study.BUNDLE
                data = axiom_study.capture(path) if args.capture else axiom_study.replay(path)
                axiom_study.show(data)
                print(path)
            return
        if args.action == "priors":
            formulas = original_drafts(t["id"] for t in study.task_list()) if args.all_drafts else suite()
            show_priors(formulas)
            return
        if args.action == "capture":
            if bool(args.task) != bool(args.formula) or (args.budget and not args.formula):
                parser.error("Use --task and --formula together. --budget applies to a custom formula.")
            custom = None
            if args.formula:
                custom = {"source": "custom", "task": args.task, "label": "User measure",
                          "expression": parse_measure(args.formula.read_text("utf-8-sig"))[1]}
            target = args.out or fresh_name("probe").with_suffix(".zip")
            if target.suffix.lower() != ".zip":
                parser.error("Provide a new .zip file for the recording.")
            if target.exists():
                parser.error(f"Choose a new output file. {target} already exists.")
            data = capture(args.seed, custom, (args.budget or 9) if custom else None)
            persist(target, data)
        else:
            target = getattr(args, "archive", BUNDLE)
            data = replay(target, out=getattr(args, "out", None))
        show(data)
        print(target)
        if report:
            with _stage(report, replace=args.action == "replay") as staged:
                staged.write_text(render_report(data), encoding="utf-8", newline="\n")
            print(report)
    except (BadZipFile, ValueError, OSError, RuntimeError, KeyError, TypeError, IndexError, OverflowError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

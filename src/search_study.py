"""Replay every policy against the same native measurements.

Each formula needs one pass over its pool. The paired seeds change which
observation the scheduler sees next, so comparisons reuse the same DAX results.
"""

from hashlib import sha256
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from axiom_study import Receipts
from context_axioms import POOL_CONTRACTS, equal, prepare
from context_scenarios import scenarios
from context_native import schema_contract
from context_policy import STRATEGIES, descriptors, priors
from context_search import evaluate_axiom, online_search, project_observation
from daxlab import input_hash
from lab_paths import ROOT
from minimize_cases import SIX_SETTINGS, study
from search_metrics import SEEDS, per_formula, summarize
from pool_study import _prefetch


BUNDLE = ROOT / "studies/context-search/search.zip"
FORMAT = "dax-budget-v1"
POOL_SEED = 1729


def formulas():
    from probe import original_drafts
    drafts = original_drafts(POOL_CONTRACTS)
    if len(drafts) != 35 or len({f["digest"] for f in drafts}) != len(drafts):
        raise ValueError("Incomplete or duplicate executable draft inventory.")
    for task in study.task_list():
        tid = task["id"]
        for kind in ("reference", "control"):
            yield dict(task=tid, group=kind, label=kind, expression=task[kind])
        for entry in drafts:
            if entry["task"] == tid:
                yield dict(task=tid, group="draft", label=entry["label"],
                           expression=entry["expression"], digest=entry["digest"])


def inspect_pool(receipts):
    """Collect one row per probe and check reference results against Python.

    The reference must satisfy its own laws before a discrepancy with it
    can count as evidence against a draft.
    """
    pools = {tid: scenarios(tid, POOL_SEED) for tid in POOL_CONTRACTS}
    records = []
    for formula in formulas():
        tid, expression = formula["task"], formula["expression"]
        pool = pools[tid]
        reference = formula["group"] == "reference"
        if receipts.session is not None:
            print(tid, formula["label"], len(pool), flush=True)
            _prefetch(tid, expression, pool, receipts, calibrate=reference)
        observations = []
        for _, case in pool:
            row = evaluate_axiom(tid, expression, case, receipts, calibrate=reference)
            if reference and row["state"] != "consistent_and_exact":
                raise ValueError(f"Reference failed its own contract on {tid}.")
            observations.append(row)
        records.append(dict(formula, rows=observations))
    return pools, records


def calibrate(pools, records):
    """Mark cells that differ from the reference, including pairs that agree on the wrong value."""
    targets = {f["task"]: f["rows"] for f in records if f["group"] == "reference"}
    for formula in records:
        tid = formula["task"]
        for (_, case), row, truth in zip(pools[tid], formula["rows"], targets[tid], strict=True):
            eps = prepare(tid, case).tolerance
            pairs = zip(row["cells"], truth["cells"], strict=True)
            row["different"] = [i for i, (cell, ref) in enumerate(pairs)
                                if not cell["error"] and not equal(cell["actual"], ref["actual"], eps)]
            if row["metamorphic"] == "self_consistent":
                row["state"] = "oracle_only_discrepancy" if row["different"] else "consistent_and_exact"
            if row["state"] == "metamorphic_violation" and not row["different"]:
                raise ValueError("A law flagged a result indistinguishable from the gold measure.")


def _validate(data, receipts, pools, records):
    used = receipts.used
    stats = data["engine"]
    if used.keys() != data["receipts"].keys() or input_hash(records) != data["observations_sha256"]:
        raise ValueError("Changed native observations or request inventory.")
    if input_hash(pools) != data["pool_sha256"]:
        raise ValueError("Changed scenario pool.")
    versions = set()
    batches = len(used)
    for receipt in used.values():
        result = receipt["result"]
        versions.add(result["version"])
        diagnostic = result["axes"]["dimension"]["matrix"].get("diagnostic")
        if diagnostic:
            batches += len(diagnostic["rows"]) + len(diagnostic["failures"])
    if (len(versions) != 1 or stats["engine_starts"] != 1 or stats["catalog_sessions"] != len(records)
            or stats["evaluations"] != len(used) or stats["query_batches"] != batches
            or not math.isfinite(stats["elapsed_seconds"]) or stats["elapsed_seconds"] <= 0):
        raise ValueError("Invalid engine inventory.")


def replay(path=BUNDLE):
    import context_evidence
    if path.resolve() == context_evidence.BUNDLE.resolve():
        return reconstruct(context_evidence.component("search"))
    if path.resolve() == BUNDLE.resolve():
        return reconstruct(context_evidence.component("search", index=path))
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != ["search.json", "sha256.txt"]:
            raise ValueError("Unexpected budget study archive inventory.")
        body = archive.read("search.json")
        if sha256(body).hexdigest() != archive.read("sha256.txt").decode("ascii"):
            raise ValueError("Invalid native archive digest.")
    return reconstruct(json.loads(body))


def reconstruct(data):
    """Recreate the pool from its seed and match each request to its recorded result."""
    if data["format"] != FORMAT or data["seed"] != POOL_SEED:
        raise ValueError("Unexpected budget study format or pool seed.")
    receipts = Receipts(recorded=data["receipts"])
    pools, records = inspect_pool(receipts)
    _validate(data, receipts, pools, records)
    return pools, records, data["engine"]


def capture(path):
    from minimize_native import NativeSession
    if path.exists() or path.suffix.lower() != ".zip":
        raise ValueError("Provide an unused ZIP path.")
    with NativeSession() as session:
        receipts = Receipts(session=session)
        pools, records = inspect_pool(receipts)
    data = {"format": FORMAT, "seed": POOL_SEED, "engine": session.metrics,
            "pool_sha256": input_hash(pools), "observations_sha256": input_hash(records),
            "receipts": receipts.used}
    body = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent, prefix=".search-") as folder:
        tmp = Path(folder) / "search.zip"
        with ZipFile(tmp, "w", ZIP_DEFLATED, compresslevel=9) as archive:
            archive.writestr("search.json", body)
            archive.writestr("sha256.txt", sha256(body).hexdigest())
        replay(tmp)
        path.hardlink_to(tmp)
    return pools, records, session.metrics


def _orders(pool, schema, expression, observations):
    """Replay each schedule by looking up a sample when the policy picks its index."""
    items = descriptors(pool)
    laws = [prepare_law for prepare_law, _ in observations]
    samples = [sample for _, sample in observations]
    prior = priors(schema, expression)
    for strategy in STRATEGIES:
        scores = prior if strategy in ("static_ast", "adaptive") else None
        for seed in SEEDS:
            stream = online_search(strategy, items, laws, samples.__getitem__, seed, scores)
            steps = list(stream)
            if sorted(i for i, _ in steps) != list(range(len(pool))):
                raise ValueError("A traversal omitted or repeated a probe.")
            yield strategy, seed, steps


def _score(formula, strategy, seed, steps):
    """Measure first hits in probes and native requests along the same traversal."""
    trace = {k: formula[k] for k in ("group", "task", "label")}
    trace.update(strategy=strategy, seed=seed, law=None, combined=None, runtime=None,
                 probes=len(steps), requests=0, order=[])
    for position, (index, verdict) in enumerate(steps, 1):
        row = formula["rows"][index]
        if verdict != row["metamorphic"]:
            raise ValueError("Online and offline law checks disagree.")
        trace["order"].append(index)
        trace["requests"] += len(row["requests"])
        event = {"probes": position, "requests": trace["requests"]}
        if verdict == "runtime_error":
            trace["runtime"] = trace["runtime"] or event
            continue
        if verdict == "metamorphic_violation":
            trace["law"] = trace["law"] or event
        if row["different"]:
            trace["combined"] = trace["combined"] or event
    return trace


def frozen_status():
    """Recover the original 27-cell verdict for each executable draft by response digest."""
    path = ROOT / "studies/cross-model/six-settings.zip"
    if sha256(path.read_bytes()).hexdigest() != SIX_SETTINGS:
        raise ValueError("Changed six-setting archive.")
    with ZipFile(path) as archive:
        groups = json.loads(archive.read("six-settings/summary.json"))["tasks"]
    return {r["draft_sha256"]: r["all_27_correct"] for group in groups.values()
            for r in group.values() if r["executable"]}


def experiment(pools, records, engine):
    schedules = []
    for formula in records:
        tid = formula["task"]
        pool = pools[tid]
        inputs = [(prepare(tid, case), project_observation(row["cells"]))
                  for (_, case), row in zip(pool, formula["rows"], strict=True)]
        schedules.append(list(_orders(pool, schema_contract(tid), formula["expression"], inputs)))

    # Calibration adds reference discrepancies to the rows in place.
    # Completing every order first keeps the two scoring criteria paired.
    calibrate(pools, records)
    status = frozen_status()
    traces, inventory = [], []
    for formula, orders in zip(records, schedules, strict=True):
        traces.extend(_score(formula, *order) for order in orders)
        item = {k: formula[k] for k in ("group", "task", "label")}
        if item["group"] == "draft":
            item["original_exact"] = status[formula["digest"]]
        rows = formula["rows"]
        item["cases"] = len(rows)
        item["cells"] = sum(len(r["cells"]) for r in rows)
        item["law"] = sum(r["state"] == "metamorphic_violation" for r in rows)
        item["oracle_only"] = sum(r["state"] == "oracle_only_discrepancy" for r in rows)
        item["runtime"] = sum(r["state"] == "runtime_error" for r in rows)
        inventory.append(item)
    return {"engine": engine, "inventory": inventory, "traces": traces,
            "summary": [r for unit in ("probes", "requests") for r in summarize(traces, unit)],
            "detail": per_formula(traces)}

"""Capture a single run of the fixed pool, independent of scheduling and budgets."""

from hashlib import sha256
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from axiom_study import Receipts
from context_axioms import POOL_CONTRACTS, equal, prepare
from context_scenarios import scenarios
from context_search import evaluate_axiom
from daxlab import input_hash
from lab_paths import ROOT
from minimize_cases import study
from pool_study import _prefetch


BUNDLE = ROOT / "studies/context-search/search.zip"
DIGEST = "PENDING"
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
    """Only the reference catalogs install StudyReference or evaluate Python answers.

    Keep calibration separate from the candidate-only observations used in search.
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
    """Post hoc differential labels. They never enter the online observation channel."""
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
    if path.resolve() == BUNDLE.resolve() and sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("The budget study archive has changed.")
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != ["search.json", "sha256.txt"]:
            raise ValueError("Unexpected budget study archive inventory.")
        body = archive.read("search.json")
        if sha256(body).hexdigest() != archive.read("sha256.txt").decode("ascii"):
            raise ValueError("Invalid native archive digest.")
    data = json.loads(body)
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

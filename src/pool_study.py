"""Exhaustive coverage audit of an unranked, reproducible scenario pool."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from axiom_study import Receipts, STATES
from context_axioms import POOL_CONTRACTS
from context_native import axiom_views, make_request
from context_scenarios import OPERATORS, scenario_hash, scenarios
from context_search import evaluate_axiom
from daxlab import input_hash
from lab_paths import ROOT
from minimize_cases import study


BUNDLE = ROOT / "studies/context-search/pool.zip"
DIGEST = "9e9300fb77de087c458f0fbc693ecb894900474cc82e636798e117d7bae59ff7"
FORMAT = "dax-pool-v1"
DELTA = "dax-pool-delta-v1"


def _prefetch(tid, expression, pool, receipts, *, calibrate=True):
    """Group imports by physical ledger. The audit still checks each exact request."""
    groups = defaultdict(dict)
    for _, case in pool:
        for view in axiom_views(tid, case):
            request = make_request(tid, expression, view, calibrate=calibrate)
            groups[input_hash(view["tables"])][input_hash(request)] = request
    for group in groups.values():
        for request in group.values():
            receipts(request)


def audit(seed, receipts):
    # Freeze every input before loading measures. No outcome selects a transformation.
    pools = {tid: scenarios(tid, seed) for tid in POOL_CONTRACTS}
    from probe import original_drafts
    tasks = {t["id"]: t for t in study.task_list()}
    draft, = [r for r in original_drafts(["07"]) if r["label"] == "Qwen2.5-Coder-7B"]
    results = {}
    for tid, pool in pools.items():
        formulas = {k: tasks[tid][k] for k in ("reference", "control")}
        if tid == draft["task"]:
            formulas["qwen"] = draft["expression"]
        entries = [{"operator": operator, "input_sha256": scenario_hash(case)}
                   for operator, case in pool]
        for kind, expression in formulas.items():
            if receipts.session is not None:
                _prefetch(tid, expression, pool, receipts)
            counts = Counter()
            for entry, (_, case) in zip(entries, pool, strict=True):
                row = evaluate_axiom(tid, expression, case, receipts, calibrate=True)
                counts[row["state"]] += 1
                entry[kind] = row
            if receipts.session is not None:
                print(tid, kind, dict(counts), flush=True)
            if kind == "reference" and counts["consistent_and_exact"] != len(pool):
                raise ValueError(f"Reference failure for {tid}.")
            if kind == "control" and (not counts["metamorphic_violation"] or counts["runtime_error"]):
                raise ValueError(f"Expected a semantic control violation for {tid}.")
        results[tid] = entries
    return results


def _rebuild(data):
    receipts = Receipts(recorded=data["receipts"])
    results = audit(data["seed"], receipts)
    if receipts.used.keys() != data["receipts"].keys():
        raise ValueError("The recorded case inventory changed.")
    stats = data["engine"]
    versions = {raw["result"]["version"] for raw in receipts.used.values()}
    catalogs = 2 * len(results) + 1
    if (stats["engine_starts"] != 1 or stats["catalog_sessions"] != catalogs or len(versions) != 1
            or stats["evaluations"] != len(receipts.used) or stats["query_batches"] != len(receipts.used)
            or not math.isfinite(stats["elapsed_seconds"]) or stats["elapsed_seconds"] <= 0):
        raise ValueError("Inconsistent pool session inventory.")
    return results


def verify(data):
    if set(data) != {"format", "seed", "engine", "results", "receipts"} or data["format"] != FORMAT:
        raise ValueError("Unknown pool recording.")
    results = _rebuild(data)
    if input_hash(results) != input_hash(data["results"]):
        raise ValueError("The observations or decisions changed.")
    return results


def _delta(data, search):
    """Keep the original clock for each shared request. Only identical results qualify."""
    own, clocks = {}, {}
    for key, receipt in data["receipts"].items():
        if (key in search and
                input_hash(dict(search[key], recorded_utc=receipt["recorded_utc"])) == input_hash(receipt)):
            clocks[key] = receipt["recorded_utc"]
        else:
            own[key] = receipt
    return {"format": DELTA, "seed": data["seed"], "engine": data["engine"],
            "receipts": own, "search_clocks": clocks, "original_sha256": input_hash(data)}


def _restore(delta, search):
    """Reconstruct the original calibrated pool, including all 1,716 receipt identities."""
    if set(delta) != {"format", "seed", "engine", "receipts", "search_clocks", "original_sha256"}:
        raise ValueError("Unexpected pool delta inventory.")
    own, clocks = delta["receipts"], delta["search_clocks"]
    if clocks.keys() & own.keys() or not clocks.keys() <= search.keys():
        raise ValueError("Missing or ambiguous shared pool receipt.")
    shared = {k: dict(search[k], recorded_utc=t) for k, t in clocks.items()}
    data = {"format": FORMAT, "seed": delta["seed"], "engine": delta["engine"],
            "receipts": {**own, **shared}}
    data["results"] = _rebuild(data)
    if input_hash(data) != delta["original_sha256"]:
        raise ValueError("Restored pool differs from the original recording.")
    return data


def capture(path, seed):
    from minimize_native import NativeSession
    if path.exists() or path.suffix.lower() != ".zip":
        raise ValueError("Provide a fresh ZIP path.")
    with NativeSession() as session:
        receipts = Receipts(session=session)
        results = audit(seed, receipts)
    data = {"format": FORMAT, "seed": seed, "engine": session.metrics,
            "results": results, "receipts": receipts.used}
    body = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent, prefix=".pool-") as folder:
        tmp = Path(folder) / "evidence.zip"
        with ZipFile(tmp, "w", ZIP_DEFLATED, compresslevel=9) as archive:
            archive.writestr("pool.json", body)
            archive.writestr("sha256.txt", sha256(body).hexdigest())
        replay(tmp)
        path.hardlink_to(tmp)
    return data


def replay(path=BUNDLE):
    if path.resolve() == BUNDLE.resolve() and sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("The recorded scenario pool has changed.")
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != ["pool.json", "sha256.txt"]:
            raise ValueError("Invalid pool archive inventory.")
        body = archive.read("pool.json")
        if sha256(body).hexdigest() != archive.read("sha256.txt").decode("ascii"):
            raise ValueError("Pool recording digest mismatch.")
    data = json.loads(body)
    if data.get("format") == DELTA:
        # Local imports avoid the search_study -> pool_study prefetch dependency.
        import context_evidence
        files = context_evidence._read(context_evidence.BUNDLE)
        return _restore(data, json.loads(files["native/search.json"])["receipts"])
    verify(data)
    return data


def show(data):
    print(f"Unranked pool, seed {data['seed']}. Control columns: violation / oracle only / runtime / exact")
    print("Task    F1 F2 F3 F4 F5 F6   Reference exact   Control")
    for tid, entries in data["results"].items():
        counts = Counter(entry["operator"] for entry in entries)
        columns = " ".join(f"{counts[k]:2}" for k in OPERATORS)
        states = Counter(entry["control"]["state"] for entry in entries)
        n = len(entries)
        print(f"{tid:>4}    {columns}      {n}/{n}           " + " / ".join(str(states[s]) for s in STATES))
    total = sum(map(len, data["results"].values()))
    triads = sum(len(e["reference"]["cells"]) == 3 for rows in data["results"].values() for e in rows)
    print(f"Reference: {total}/{total} verified ({total - triads} pairs, {triads} triads). "
          f"Controls caught by a law: {len(data['results'])}/{len(POOL_CONTRACTS)}.")
    qwen = Counter(e["qwen"]["state"] for e in data["results"]["07"])
    print("Qwen2.5-Coder-7B (07), same columns: " + " / ".join(str(qwen[s]) for s in STATES))
    stats = data["engine"]
    print(f"{stats['evaluations']} native requests, {stats['catalog_sessions']} catalogs, "
          f"{stats['engine_starts']} engine start, {stats['elapsed_seconds']:.2f}s recorded.")

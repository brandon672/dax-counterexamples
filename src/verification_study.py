"""Check finite-domain coverage and single-deletion proofs against recorded Tabular results."""
from collections import Counter
from hashlib import sha256
from statistics import mean
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from axiom_study import Receipts
from bounded_native import audit_panel
from context_bounded import DATES
from context_axioms import prepare
from context_native import schema_contract
from context_policy import descriptors, priors
from context_reduce import components, failure_signature, minimize_context, size
from context_search import online_search, project_observation
from daxlab import input_hash
from lab_paths import ROOT
import search_study


BASE = ROOT / "studies/context-search"
BOUNDED = BASE / "bounded.zip"
BUNDLE = BASE / "minimal.zip"


def _bounded(receipts):
    results = []
    formulas = list(search_study.formulas())
    for tid in DATES:
        members = [f for f in formulas if f["task"] == tid]
        panel = audit_panel(tid, members, receipts)
        for f, row in zip(members, panel, strict=True):
            if f["group"] == "reference" and not row["certificate"]:
                raise ValueError("The official measure failed its bounded audit.")
            results.append(dict(task=tid, group=f["group"], label=f["label"], **row))
    return results


def reconstruct(data, kind, run):
    """Replay the verification jobs and reconcile their native requests with the session totals."""
    if data["format"] != kind:
        raise ValueError("Incorrect certificate format.")
    evaluator = Receipts(recorded=data["receipts"])
    rows = run(evaluator)
    if evaluator.used.keys() != data["receipts"].keys():
        raise ValueError("Certificate receipt inventory mismatch.")
    stats = data["engine"]
    versions = set()
    batches = (sum(r["counts"]["physical_states"] for r in rows)
               if kind == "bounded-native-v1" else len(evaluator.used))
    for raw in evaluator.used.values():
        versions.add(raw["result"]["version"])
        extra = raw["result"]["axes"]["dimension"]["matrix"].get("diagnostic")
        if extra:
            batches += len(extra["rows"]) + len(extra["failures"])
    # When reductions reuse the bounded session, the grid already accounts
    # for its engine start.
    starts = 0 if kind == "joint-native-v1" and stats.get("continued_from") == "bounded" else 1
    if (stats["engine_starts"] != starts or len(versions) != 1
            or stats["evaluations"] != len(evaluator.used) or stats["query_batches"] != batches
            or not math.isfinite(stats["elapsed_seconds"]) or stats["elapsed_seconds"] <= 0):
        raise ValueError("Invalid verification session inventory.")
    return dict(data, results=rows)


def _verify(data, kind, run):
    rebuilt = reconstruct(data, kind, run)
    if input_hash(rebuilt["results"]) != input_hash(data["results"]):
        raise ValueError("Certificate or trajectory mismatch.")
    return rebuilt


def _read(path, kind, run):
    if path.resolve() in (BOUNDED.resolve(), BUNDLE.resolve()):
        from context_evidence import component
        which = "bounded" if kind == "bounded-native-v1" else "minimal"
        return _verify(component(which, index=path), kind, run)
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != ["certificates.json", "sha256.txt"]:
            raise ValueError("Incorrect verification archive inventory.")
        body = archive.read("certificates.json")
        if sha256(body).hexdigest() != archive.read("sha256.txt").decode("ascii"):
            raise ValueError("Incorrect verification archive digest.")
    return _verify(json.loads(body), kind, run)


def _persist(path, data):
    if path.exists() or path.suffix.lower() != ".zip":
        raise ValueError("Provide a fresh ZIP path.")
    body = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent, prefix=".verification-") as folder:
        tmp = Path(folder) / "archive.zip"
        with ZipFile(tmp, "w", ZIP_DEFLATED, compresslevel=9) as archive:
            archive.writestr("certificates.json", body)
            archive.writestr("sha256.txt", sha256(body).hexdigest())
        path.hardlink_to(tmp)


def replay_bounded(path=BOUNDED):
    return _read(path, "bounded-native-v1", _bounded)


def _identity(row):
    return row["task"], row["label"]


def _pool_jobs(pools, records):
    """Select one witness per detected draft and two multi-table controls.

    A law violation can be reproduced without the reference, so even a
    later law hit takes precedence over an earlier differential mismatch.
    Adaptive seed zero fixes the order within each class.
    """
    search_study.calibrate(pools, records)
    for f in records:
        tid = f["task"]
        if f["group"] != "draft" and not (f["group"] == "control" and tid in ("08", "10")):
            continue
        pool = pools[tid]
        laws = [prepare(tid, c) for _, c in pool]
        prior = priors(schema_contract(tid), f["expression"])
        observations = [project_observation(r["cells"]) for r in f["rows"]]
        steps = list(online_search("adaptive", descriptors(pool), laws, observations.__getitem__, 0, prior))
        for target in ("metamorphic_violation", "oracle_only_discrepancy"):
            index = next((i for i, _ in steps if f["rows"][i]["state"] == target), None)
            if index is not None:
                yield _job(f, "pool", pool[index][1], target, index)
                break


def _job(formula, source, example, target, index=None):
    return {"source": source, "group": formula["group"], "task": formula["task"],
            "label": formula["label"], "expression": formula["expression"], "case": example,
            "target": target, "index": index}


def _scope_jobs(scope):
    by_key = {_identity(f): f for f in search_study.formulas()}
    for entry in scope["results"]:
        if entry["group"] == "draft" and entry["case"] is not None:
            target = "metamorphic_violation" if entry["status"] == "violation" else "oracle_only_discrepancy"
            yield _job(by_key[_identity(entry)], "bounded", entry["case"], target)


def _prove(job, evaluator):
    if evaluator.session is not None:
        print(job["source"], job["task"], job["label"], job["target"], flush=True)
    case = job["case"]
    proof = minimize_context(job["task"], job["expression"], case, evaluator,
                             calibrate=job["target"] == "oracle_only_discrepancy")
    trace = proof["trace"]
    if (proof["before"]["state"] != job["target"]
            or failure_signature(proof["after"]) != proof["signature"]
            or trace["minimal"] != components(proof["case"])
            or [r["removed"] for r in trace["certificate"]] != trace["minimal"]
            or any(r["matches"] for r in trace["certificate"])):
        raise ValueError("A deletion certificate did not preserve the original failure.")
    # A failed deletion proves necessity only if its trial kept every
    # other member of the final witness.
    for deletion in trace["certificate"]:
        expected = [k for k in trace["minimal"] if k != deletion["removed"]]
        trial = trace["evaluations"][deletion["evaluation"]]
        if trial["remaining"] != expected or trial["verdict"]["matches"]:
            raise ValueError("Incomplete single-element proof.")
    meta = {k: job[k] for k in ("source", "group", "task", "label", "index")}
    return dict(meta, initial=case, formula_sha256=input_hash(job["expression"]), **proof)


def _scope_path(path):
    return BOUNDED if path.resolve() == BUNDLE.resolve() else path.with_name(path.stem + "-bounded.zip")


def joint_runner(pools, records, bounded):
    """Fix the reduction jobs from this run so replay checks the same starting cases."""
    jobs = [*_pool_jobs(pools, records), *_scope_jobs(bounded)]

    def run(receipts):
        return [_prove(job, receipts) for job in jobs]

    return run


def capture_panel(pools, records):
    """Collect the extended grid and the newly selected reductions in one session."""
    from minimize_native import NativeSession
    with NativeSession() as session:
        grid = Receipts(session=session)
        results = _bounded(grid)
        first = session.metrics.copy()
        bounded = dict(format="bounded-native-v1", results=results, receipts=grid.used, engine=first)
        checks = Receipts(session=session)
        witnesses = joint_runner(pools, records, bounded)(checks)
    elapsed = {k: v - first[k] for k, v in session.metrics.items()}
    minimal = dict(format="joint-native-v1", results=witnesses, receipts=checks.used,
                   engine=dict(elapsed, continued_from="bounded"))
    return bounded, minimal


def capture(path, *, search_path=search_study.BUNDLE):
    if path.exists() or path.suffix.lower() != ".zip" or _scope_path(path).exists():
        raise ValueError("Choose an unused ZIP path for the joint certificates.")
    pools, records, _ = search_study.replay(search_path)
    bounded, minimal = capture_panel(pools, records)
    _verify(bounded, "bounded-native-v1", _bounded)
    _verify(minimal, "joint-native-v1", joint_runner(pools, records, bounded))
    _persist(_scope_path(path), bounded)
    _persist(path, minimal)
    return {"bounded": bounded, "minimal": minimal}


def replay(path=BUNDLE):
    pools, records, _ = search_study.replay()
    bounded = replay_bounded(_scope_path(path))
    run = joint_runner(pools, records, bounded)
    return {"bounded": bounded, "minimal": _read(path, "joint-native-v1", run)}


def deletion_reasons(row):
    trace = row["trace"]
    return Counter(trace["evaluations"][entry["evaluation"]]["verdict"]["reason"]
                   for entry in trace["certificate"])


def aggregate(rows):
    if not rows:
        raise ValueError("No witnesses to summarize.")
    def averages(key):
        sizes = [size(row[key]) for row in rows]
        return {axis: mean(s[axis] for s in sizes) for axis in ("rows", "entities", "dates")}
    return averages("initial"), averages("case")


def rescue_counts(data, endpoint):
    """Count recoveries among previously faulty drafts whose tasks have a bounded domain."""
    if endpoint not in ("law", "combined"):
        raise ValueError("Unknown detection endpoint.")
    status = search_study.frozen_status()
    faulty = {_identity(f) for f in search_study.formulas() if f["group"] == "draft"
              and f["task"] in DATES and not status[f["digest"]]}
    pooled = {_identity(r) for r in data["minimal"]["results"]
              if r["source"] == "pool" and r["group"] == "draft"
              and (endpoint == "combined" or r["signature"]["state"] == "metamorphic_violation")}
    bounded = {_identity(r) for r in data["bounded"]["results"]
               if r["group"] == "draft" and (r["status"] == "violation"
               or endpoint == "combined" and r["status"] == "oracle_only_discrepancy")}
    return sorted(faulty - pooled), sorted((faulty - pooled) & bounded)


def show(data):
    print("Bounded check: task, formula, canonical ledgers, selections, laws, status")
    for row in data["bounded"]["results"]:
        counts = row["counts"]
        print(row["task"], row["label"], counts["ledgers"], counts["selections"],
              counts["laws"], row["status"])
    print("Joint witnesses: physical rows / selected entities / selected dates")
    rows = data["minimal"]["results"]
    for row in rows:
        print(row["source"], row["task"], row["label"], row["signature"]["state"],
              row["signature"]["axiom"], list(size(row["initial"]).values()), "->",
              list(size(row["case"]).values()), len(row["trace"]["certificate"]), "checks")
    main = [r for r in rows if r["group"] == "draft" and r["source"] == "pool"]
    print(len(main), "distinct search drafts. Mean sizes:", aggregate(main))
    for label in ("law", "combined"):
        eligible, rescued = rescue_counts(data, label)
        if eligible:
            print(f"Bounded {label}: {len(rescued)} of {len(eligible)} missed drafts recovered: {rescued}")
        else:
            print(f"Bounded {label}: no missed faulty drafts in the bounded panel.")
    for key in ("bounded", "minimal"):
        stats = data[key]["engine"]
        print(f"{key}: {stats['evaluations']} imports, {stats['query_batches']} query batches, "
              f"{stats['elapsed_seconds']:.2f}s, {stats['engine_starts']} new engine starts.")

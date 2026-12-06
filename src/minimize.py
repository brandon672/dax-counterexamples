"""Reduce an observed DAX aggregation failure or replay a recorded reduction."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter
from zipfile import ZIP_DEFLATED, ZipFile

from daxlab import input_hash
from ddmin import reduce_rows, replay_rows
from lab_paths import ROOT
from minimize_cases import load_cases


BUNDLE = ROOT / "studies/minimization/evidence.zip"
METHODS = {"A": ("ddmin",), "B": ("ddmin", "linear"), "C": ("ddmin",)}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def signature(case):
    return "historical" if case.id == "C" else "strict"


def case_input(case):
    return {"case": case.id, "title": case.title, "provenance": case.provenance,
            "row_ids": list(case.ids), "rows": case.rows, "initial_request": case.request(case.ids)}


def observe(case, subsets, session, receipts):
    decisions, requests, positions = [], [], []
    for subset in subsets:
        reason = case.precheck(subset)
        decisions.append(reason)
        if reason is None:
            positions.append(len(decisions) - 1)
            requests.append(case.request(subset))
    if requests:
        answers = session.evaluate_many(requests)
        require(len(answers) == len(requests), "Native session returned the wrong number of receipts.")
        for i, request, raw in zip(positions, requests, answers):
            key = input_hash(request)
            require(raw["input_sha256"] == key and key not in receipts, "Unexpected or duplicate native receipt.")
            receipts[key] = raw
            decisions[i] = case.adjudicate(subsets[i], raw, predicate=signature(case))
    return decisions


def run_arm(case, method):
    from minimize_native import NativeSession
    receipts = {}
    start = perf_counter()
    with NativeSession() as engine:
        trace = reduce_rows(case.ids, lambda subsets: observe(case, subsets, engine, receipts), method=method)
    wall = perf_counter() - start
    first = receipts[input_hash(case.request(case.ids))]
    strict = case.adjudicate(case.ids, first, predicate="strict")
    return {"case": case.id, "method": method, "predicate": signature(case), "input": case_input(case),
            "initial_strict_verdict": strict, "trace": trace, "native": receipts,
            "engine_metrics": engine.metrics, "wall_seconds": wall}


def verify_arm(case, method, arm):
    require(arm["case"] == case.id and arm["method"] == method and arm["predicate"] == signature(case),
            "Wrong case, strategy or failure predicate.")
    require(arm["input"] == case_input(case), "Original evidence, formula or input rows have changed.")
    trace = arm["trace"]
    require(trace["method"] == method and trace["initial"] == list(case.ids), "Unexpected reduction input.")
    replay_rows(trace)
    require(trace["one_minimal"], "Single-deletion certification failed.")
    raw_by_hash = arm["native"]
    used = set()
    query_batches = 0
    versions = set()
    for evaluation in trace["evaluations"]:
        subset = evaluation["remaining"]
        verdict = case.precheck(subset)
        if verdict is None:
            request = case.request(subset)
            key = input_hash(request)
            require(key in raw_by_hash and raw_by_hash[key]["input_sha256"] == key, "Missing native evidence.")
            raw = raw_by_hash[key]
            versions.add(raw["result"]["version"])
            query_batches += sum(len(batch) for axis in request["queries"].values() for batch in axis.values())
            verdict = case.adjudicate(subset, raw, predicate=signature(case))
            used.add(key)
        require(verdict == evaluation["verdict"], f"Native or structural verdict changed for {subset}.")
    require(used == raw_by_hash.keys(), "Surplus native evidence.")
    initial = raw_by_hash[input_hash(case.request(case.ids))]
    strict = case.adjudicate(case.ids, initial, predicate="strict")
    require(strict == arm["initial_strict_verdict"], "Strict starting verdict changed.")
    require(strict["matches"] == (case.id != "C"), "Starting signature conflicts with the source study.")
    if "original_cells" in case.provenance:
        original = {(c.get("entity", c.get("account")), c.get("date", c.get("day"))): c
                    for c in case.provenance["original_cells"]}
        for cell in strict["cells"]:
            prior = original[cell["entity"], cell["date"]]
            require(all(cell[k] == prior[k] for k in ("expected", "actual", "state")),
                    "An occupied cell disagrees with the archived study's original observation.")
    metrics = arm["engine_metrics"]
    require(metrics["evaluations"] == len(used) and metrics["query_batches"] == query_batches
            and metrics["engine_starts"] == metrics["catalog_sessions"] == 1 and len(versions) == 1,
            "Unexpected native evaluation count, engine version or session inventory.")
    require(all(math.isfinite(v) for v in (arm["wall_seconds"], metrics["elapsed_seconds"]))
            and 0 <= trace["metrics"]["elapsed_seconds"] <= metrics["elapsed_seconds"] <= arm["wall_seconds"],
            "Invalid recorded elapsed time.")


def verify_pair(arms):
    if "B-ddmin" in arms:
        def decisions(arm):
            return {tuple(e["remaining"]): e["verdict"] for e in arm["trace"]["evaluations"]}
        d, l = decisions(arms["B-ddmin"]), decisions(arms["B-linear"])
        for subset in d.keys() & l.keys():
            require(d[subset] == l[subset], "Independent strategies disagree on the same subset.")


def text_bytes(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def save(path, arms):
    files = {f"{key}.json": text_bytes(value) for key, value in arms.items()}
    manifest = {"format": 1, "sha256": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}}
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=".ddmin-", suffix=".zip", delete=False) as temp:
        staged = Path(temp.name)
    try:
        with ZipFile(staged, "w", ZIP_DEFLATED, compresslevel=9) as archive:
            archive.writestr("manifest.json", text_bytes(manifest))
            for name, payload in files.items():
                archive.writestr(name, payload)
        with ZipFile(staged) as archive:
            require(archive.testzip() is None, "ZIP verification failed.")
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def load(path):
    with ZipFile(path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        hashes = manifest["sha256"]
        allowed = {f"{c}-{m}.json" for c, methods in METHODS.items() for m in methods}
        names = archive.namelist()
        require(manifest["format"] == 1 and hashes and hashes.keys() <= allowed
                and set(names) == {"manifest.json", *hashes} and len(names) == len(set(names)),
                "Invalid reduction archive inventory.")
        arms = {}
        for name, expected in hashes.items():
            body = archive.read(name)
            require(hashlib.sha256(body).hexdigest() == expected, f"Archive checksum mismatch for {name}.")
            arms[name[:-5]] = json.loads(body)
        return arms


def report(arms):
    for key, arm in arms.items():
        trace, engine = arm["trace"], arm["engine_metrics"]
        print(f"{key}: {len(trace['initial'])} -> {len(trace['minimal'])} rows {trace['minimal']}; "
              f"{engine['evaluations']} native evaluations, {engine['engine_starts']} engine start, "
              f"{arm['wall_seconds']:.3f} s; {len(trace['certificate'])} single deletions checked.")
        if not arm["initial_strict_verdict"]["matches"]:
            print("  Strict initial predicate rejected. This arm certifies the historical failure signature.")
        for deletion in trace["certificate"]:
            verdict = trace["evaluations"][deletion["evaluation"]]["verdict"]
            print(f"  remove {deletion['removed']}: {verdict['reason']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "replay"), default="replay", nargs="?")
    parser.add_argument("--case", choices=("all", *METHODS), default="all",
                        help="Study case. B includes both ddmin and sequential deletion.")
    parser.add_argument("--archive", type=Path, help="ZIP file to read or write.")
    args = parser.parse_args()
    cases = load_cases()
    selected = list(METHODS) if args.case == "all" else [args.case]
    planned = [(cases[c], m) for c in selected for m in METHODS[c]]
    if args.action == "run":
        path = args.archive or ROOT / "runs/minimize" / args.case / "evidence.zip"
        arms = {}
        for case, method in planned:
            print(f"Running {case.id} {method}...", flush=True)
            arm = run_arm(case, method)
            verify_arm(case, method, arm)
            arms[f"{case.id}-{method}"] = arm
        verify_pair(arms)
        save(path, arms)
    else:
        path = args.archive or BUNDLE
        archive = load(path)
        arms = {}
        for case, method in planned:
            key = f"{case.id}-{method}"
            require(key in archive, f"Archive has no {key} run. Select a recorded case using --case.")
            verify_arm(case, method, archive[key])
            arms[key] = archive[key]
        verify_pair(arms)
    report(arms)
    print(path)


if __name__ == "__main__":
    main()

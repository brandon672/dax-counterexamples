"""Reconstruct a fixed two-ledger soundness audit from native observations."""
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from axiom_cases import cases
from context_axioms import CONTRACTS, COUNT
from context_search import evaluate_axiom
from daxlab import input_hash
from lab_paths import ROOT
from minimize_cases import SIX_SETTINGS, study


BUNDLE = ROOT / "studies/context-search/axioms.zip"
DIGEST = "a5b172f2c306a09f0643cb4857925bcf8e3d4e6a97fa18bebfa230c78ac22bec"
SOURCES = ("screen", "synthetic")
STATES = ("metamorphic_violation", "oracle_only_discrepancy", "runtime_error", "consistent_and_exact")


def _conversion_draft():
    path = ROOT / "studies/cross-model/six-settings.zip"
    if sha256(path.read_bytes()).hexdigest() != SIX_SETTINGS:
        raise ValueError("Original draft archive has changed.")
    with ZipFile(path) as archive:
        return json.loads(archive.read("openai-4.1-16384/07.json"))["expression"]


class Receipts:
    """Identical requests can support two separate laws on one partition."""

    def __init__(self, session=None, recorded=None):
        if (session is None) == (recorded is None):
            raise ValueError("Choose live execution or a native recording.")
        self.session, self.recorded = session, recorded
        self.used = {}

    def __call__(self, request):
        key = input_hash(request)
        if key not in self.used:
            if self.session is not None:
                self.used[key] = self.session.evaluate(request)
            else:
                if key not in self.recorded:
                    raise ValueError("Missing observation for an axiom request.")
                self.used[key] = self.recorded[key]
        return self.used[key]


def custom(tid, expression, evaluate):
    """A local measure sees neither an installed reference nor a Python answer."""
    return [dict(source=source, **evaluate_axiom(tid, expression, example, evaluate))
            for source in SOURCES for example in cases(tid, source)]


def audit(evaluate, *, verbose=False):
    tasks = {t["id"]: t for t in study.task_list()}
    results = []
    for tid, names in CONTRACTS.items():
        fixtures = {source: cases(tid, source) for source in SOURCES}
        for entries in fixtures.values():
            if Counter(e["axiom"] for e in entries) != Counter(names):
                raise ValueError(f"Missing or duplicate axiom for {tid}.")
        screen = []
        for kind in ("reference", "control", "candidate_only"):
            calibrated = kind != "candidate_only"
            expression = tasks[tid][kind if calibrated else "control"]
            for source in SOURCES if calibrated else ("screen",):
                rows = [evaluate_axiom(tid, expression, example, evaluate, calibrate=calibrated)
                        for example in fixtures[source]]
                if verbose:
                    print(tid, kind, source, " ".join(r["state"] for r in rows), flush=True)
                if kind == "reference" and any(r["state"] != "consistent_and_exact" for r in rows):
                    raise ValueError(f"Soundness failure for {tid} on {source}.")
                if kind == "control" and (not any(r["state"] == "metamorphic_violation" for r in rows)
                                          or any(r["state"] == "runtime_error" for r in rows)):
                    raise ValueError(f"Control for {tid} must trigger a semantic violation on {source}.")
                if not calibrated:
                    for check, target in zip(rows, screen, strict=True):
                        projected = [{k: v for k, v in cell.items() if k != "expected"} for cell in target["cells"]]
                        if check["cells"] != projected or check["state"] != target["metamorphic"]:
                            raise ValueError("Candidate-only outputs or decisions changed during calibration.")
                elif kind == "control" and source == "screen":
                    screen = rows
                results.append({"task": tid, "kind": kind, "source": source, "checks": rows})
    # A genuine failed batch, kept out of both the positive and negative controls.
    example = next(c for c in cases("07", "screen") if c["axiom"] == COUNT)
    for calibrated in (True, False):
        item = evaluate_axiom("07", _conversion_draft(), example, evaluate, calibrate=calibrated)
        if item["state"] != "runtime_error" or not all(c["error"] for c in item["cells"]):
            raise ValueError("The isolated conversion regression did not reproduce.")
        results.append({"task": "07", "kind": "conversion" if calibrated else "conversion_only",
                        "source": "screen", "checks": [item]})
    return results


def verify(data):
    if set(data) != {"format", "engine", "results", "receipts"} or data["format"] != "dax-axioms-v1":
        raise ValueError("Unknown axiom recording.")
    evaluator = Receipts(recorded=data["receipts"])
    results = audit(evaluator)
    if input_hash(results) != input_hash(data["results"]) or evaluator.used.keys() != data["receipts"].keys():
        raise ValueError("The recorded decisions or inventory changed.")
    stats = data["engine"]
    versions, batches = set(), len(evaluator.used)
    for raw in evaluator.used.values():
        result = raw["result"]
        versions.add(result["version"])
        info = result["axes"]["dimension"]["matrix"].get("diagnostic")
        if info:
            batches += len(info["rows"]) + len(info["failures"])
    if (len(versions) != 1 or stats["engine_starts"] != 1 or stats["evaluations"] != len(evaluator.used)
            or stats["query_batches"] != batches or stats["catalog_sessions"] != len(CONTRACTS) * 3 + 2
            or not math.isfinite(stats["elapsed_seconds"]) or stats["elapsed_seconds"] <= 0):
        raise ValueError("Inconsistent native run inventory.")
    return results


def capture(path):
    from minimize_native import NativeSession
    if path.exists() or path.suffix.lower() != ".zip":
        raise ValueError("Provide a fresh ZIP path.")
    with NativeSession() as session:
        evaluator = Receipts(session=session)
        results = audit(evaluator, verbose=True)
    data = {"format": "dax-axioms-v1", "engine": session.metrics, "results": results, "receipts": evaluator.used}
    verify(data)
    body = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent, prefix=".axioms-") as folder:
        tmp = Path(folder) / "evidence.zip"
        with ZipFile(tmp, "w", ZIP_DEFLATED, compresslevel=9) as archive:
            archive.writestr("axioms.json", body)
            archive.writestr("sha256.txt", sha256(body).hexdigest())
        replay(tmp)
        path.hardlink_to(tmp)
    return data


def replay(path=BUNDLE):
    if path.resolve() == BUNDLE.resolve() and sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("The published axiom recording has changed.")
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != ["axioms.json", "sha256.txt"]:
            raise ValueError("Invalid axiom archive inventory.")
        body = archive.read("axioms.json")
        if sha256(body).hexdigest() != archive.read("sha256.txt").decode("ascii"):
            raise ValueError("Axiom recording digest mismatch.")
    data = json.loads(body)
    verify(data)
    return data


def show(data):
    print("Task   Reference exact   Control: violation / oracle only / runtime / exact")
    for tid in CONTRACTS:
        rows = [r for r in data["results"] if r["task"] == tid]
        n = sum(len(r["checks"]) for r in rows if r["kind"] == "reference")
        counts = Counter(c["state"] for r in rows if r["kind"] == "control" for c in r["checks"])
        print(f"{tid:>4}   {n}/{n}                " + " / ".join(str(counts[s]) for s in STATES))
    stats = data["engine"]
    print("Candidate-only screen decisions verified. GPT-4.1 conversion reproduced on all three totals.")
    print(f"{stats['evaluations']} requests, {stats['query_batches']} batches, "
          f"{stats['catalog_sessions']} catalogs, {stats['engine_starts']} process, "
          f"{stats['elapsed_seconds']:.2f}s recorded.")

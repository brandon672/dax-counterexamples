"""Exploratory development panel. Replay is offline unless --capture is explicit."""
import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "src"))

import context_external as external
import development as dev
import probe_schema
from probe_quality import diagnose
from request_identity import input_hash

SEED = 1729
# Three variants with increasing entity widths. Each contains one full cycle of
# idle entity, idle date, entity partition and date partition, in that order.
INDICES = [4 * v + j for v in (0, 7, 14) for j in range(4)]
ARMS = ("baseline-v2", "conditioned-v1")
ARCHIVE = HERE / "development.zip"
DIGEST = "42379b084c4a5d5583a01909bfb730d8be456c36eaaee0e46653574573fbaf18"


def plans():
    for name in dev.CASES:
        spec = dev.model(name)
        for mutant in (False, True):
            yield name, mutant, spec, dev.expression(name, mutant)


def collect(session):
    """Keep duplicate calls in both arms. The invocation order alternates by probe."""
    log = []
    for i, (name, mutant, spec, expr) in enumerate(plans()):
        model = probe_schema.contract(spec)
        groups = {}
        for arm in ARMS:
            start = perf_counter_ns()
            pool, _ = external.inputs(spec, expr, SEED, arm)
            groups[arm] = (pool, dict(build_ns=perf_counter_ns() - start, pool=input_hash(pool), calls=[]))
        for j, index in enumerate(INDICES):
            for arm in (ARMS if (i+j) % 2 == 0 else ARMS[::-1]):
                pool, run = groups[arm]

                def timed(request):
                    assert request["reference"] is None
                    start = perf_counter_ns()
                    receipt = session.evaluate(request)
                    run["calls"].append(dict(ns=perf_counter_ns() - start, receipt=receipt))
                    return receipt

                external.observe(spec, model, expr, pool[index][1], timed)
        log.append(dict(name=name, mutant=mutant, schema=spec, expression=expr,
                        runs={arm: x[1] for arm, x in groups.items()}))
        print(f"{i+1}: {name} / {'variant' if mutant else 'correct'}", flush=True)
    return dict(format="development-inputs-v1", seed=SEED, indices=INDICES, assignments=log,
                version=session.version, metrics=session.metrics)


def replay_arm(spec, expr, model, arm, run, version):
    pool, analysis = external.inputs(spec, expr, SEED, arm)
    if input_hash(pool) != run["pool"]:
        raise ValueError("Pool changed.")
    steps = []
    for index, record in zip(INDICES, run["calls"], strict=True):
        receipt = record["receipt"]
        if receipt["result"]["version"] != version or record["ns"] <= 0:
            raise ValueError("Inconsistent engine or missing time.")
        op, case = pool[index]
        result = external.observe(spec, model, expr, case, lambda request: receipt)
        steps.append(dict(result, index=index, operator=op))
    quality = diagnose(spec, analysis, pool, steps, arm)
    return steps, pool, quality


def replay(data):
    if (data["format"], data["seed"], data["indices"]) != ("development-inputs-v1", SEED, INDICES):
        raise ValueError("Different development protocol.")
    summary = []
    for assignment, (name, mutant, spec, expr) in zip(data["assignments"], plans(), strict=True):
        runs = assignment["runs"]
        if (assignment["name"], assignment["mutant"], assignment["schema"], assignment["expression"]) != (
                name, mutant, spec, expr) or set(runs) != set(ARMS):
            raise ValueError("Changed development fixture.")
        model = probe_schema.contract(spec)
        for arm in ARMS:
            run = runs[arm]
            steps, pool, quality = replay_arm(spec, expr, model, arm, run, data["version"])
            # These hand-written checks are for scoring only, after the final request.
            eligible = wrong = errors = 0
            hit = []
            for step in steps:
                idx = step["index"]
                case = pool[idx][1]
                expected = dev.counts(name, case)
                eligible += sum(x > 0 for x in expected)
                errors += sum(c["error"] for c in step["cells"])
                wrong += sum(c["actual"] != x for x, c in zip(expected, step["cells"], strict=True)
                             if not c["error"])
                if step["state"] == "metamorphic_violation":
                    hit.append(idx)
            if eligible != quality["eligible"]:
                raise ValueError(f"Mismatch against the independent row tally for {name}.")
            thresholds = quality["boundaries"]
            covered = sum(bool(b[k]) for b in thresholds for k in ("below", "equal", "above"))
            role = "correct" if not mutant else "equivalent" if name == "restricted" else dev.CASES[name][1]
            summary.append(dict(case=name, role=role, generator=arm, requests=len(steps),
                                contexts=quality["contexts"], eligible=eligible, outputs=quality["distinct_outputs"],
                                conditions=len(quality["conditions"]), boundary_bins=covered, possible_bins=3*len(thresholds),
                                states=quality["states"], selections=quality["selections"], errors=errors,
                                wrong_cells=wrong, violations=len(hit), first_index=hit[0] if hit else "",
                                build_ns=run["build_ns"], native_ns=sum(c["ns"] for c in run["calls"])))
    if data["metrics"]["evaluations"] != sum(r["requests"] for r in summary):
        raise ValueError("Native cost mismatch.")
    return summary


def table(rows):
    buf = StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def capture(path):
    from minimize_native import NativeSession
    if path.suffix.lower() != ".zip" or path.exists():
        raise ValueError("Choose a new zip path.")
    with NativeSession() as session:
        data = collect(session)
    with ZipFile(path, "x", ZIP_DEFLATED) as out:
        out.writestr("native.json", json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    print("SHA-256", sha256(path.read_bytes()).hexdigest(), flush=True)
    return data


def verify(path=ARCHIVE):
    if path.resolve() == ARCHIVE.resolve() and sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Development archive digest mismatch.")
    with ZipFile(path) as archive:
        data = json.loads(archive.read("native.json"))
    rows = replay(data)
    if table(rows) != path.with_suffix(".csv").read_bytes():
        raise ValueError("Development table mismatch.")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--capture", type=Path, help="Run Power BI and write a NEW ZIP and CSV pair")
    group.add_argument("--check", action="store_true", help="Verify bundled receipts and CSV (default)")
    args = parser.parse_args()
    if args.capture:
        path = args.capture
        csv_path = path.with_suffix(".csv")
        if csv_path.exists():
            parser.error("Provide a fresh output stem.")
        rows = replay(capture(path))
        with csv_path.open("xb") as out:
            out.write(table(rows))
    else:
        rows = verify()
    print("Exploratory development panel. Equal fixed request budgets, no scheduling.")
    for arm in ARMS:
        group = [r for r in rows if r["generator"] == arm]
        print(arm, len(group), "formulas", sum(r["requests"] for r in group), "requests",
              sum(r["eligible"] for r in group), "matched contexts",
              sum(bool(r["violations"]) for r in group), "flagged formulas")


if __name__ == "__main__":
    main()

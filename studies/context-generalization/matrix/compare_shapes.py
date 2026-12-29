"""Rebuild a development comparison and its shape-aware 1-minimal certificates."""
import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parents[2] / "src"))
import matrix_panel as panel
import context_external
import probe_report
import probe_schema
import shape_cases
import shape_native
import shape_reduce
from axiom_study import Receipts
from request_identity import input_hash

ARCHIVE = HERE / "matrix.zip"
DIGEST = "74b169e1b87b792b366c096e7b2f065e4af0455a6043d61bcf8e1cc018a8f25c"
ARMS = ("filters", "mixed")


def observe(spec, model, expr, case, evaluate):
    if "groups" in case:
        return shape_native.observe(spec, model, expr, case, evaluate,
                                    inspect_only=not spec["query_axioms"])
    return context_external.observe(spec, model, expr, case, evaluate)


def collect(session):
    """Interleave arms, paying for every request, including controls shared across arms."""
    runs = {}
    for i, (name, (role, expr)) in enumerate(panel.PANEL.items()):
        spec = panel.contract(name)
        model = probe_schema.contract(spec)
        arms = panel.arms(spec, model)
        runs[name] = dict(expression=expr, spec=spec, role=role, filters=[], mixed=[])
        for j in range(12):
            for arm in (ARMS if (i+j) % 2 == 0 else ARMS[::-1]):
                def timed(request):
                    start = perf_counter_ns()
                    receipt = session.evaluate(request)
                    runs[name][arm].append(dict(ns=perf_counter_ns()-start, receipt=receipt))
                    return receipt
                observe(spec, model, expr, arms[arm][j], timed)
        print(i+1, name, flush=True)
    return dict(version=session.version, stats=dict(session.metrics), runs=runs)


def score(data):
    if set(data["runs"]) != set(panel.PANEL):
        raise ValueError("Changed development inventory.")
    rows, hits = [], {}
    for name, (role, expr) in panel.PANEL.items():
        run = data["runs"][name]
        spec = panel.contract(name)
        model = probe_schema.contract(spec)
        if (run["expression"], run["role"], run["spec"]) != (expr, role, spec):
            raise ValueError("Changed development formula or declaration.")
        for arm, cases in panel.arms(spec, model).items():
            steps = []
            for case, call in zip(cases, run[arm], strict=True):
                receipt = call["receipt"]
                if receipt["result"]["version"] != data["version"] or call["ns"] <= 0:
                    raise ValueError("Invalid engine metadata.")
                step = observe(spec, model, expr, case, lambda request: receipt)
                if "groups" in case and step["state"] == "metamorphic_violation":
                    hits.setdefault(name, (spec, model, expr, case))
                steps.append(step)
            if len({s["requests"][0] for s in steps}) != 12:
                raise ValueError("Every arm requires twelve distinct native inputs.")
            rows.append(dict(name=name, role=role, arm=arm, requests=len(steps),
                             cells=sum(len(s["cells"]) for s in steps),
                             failed_cells=sum(c["error"] for s in steps for c in s["cells"]),
                             skipped_laws=sum(s["state"] == "inapplicable" for s in steps),
                             filter_hits=sum(s["state"] == "metamorphic_violation" and "groups" not in s for s in steps),
                             matrix_hits=sum(s["state"] == "metamorphic_violation" and "groups" in s for s in steps),
                             native_ns=sum(c["ns"] for c in run[arm])))
    if data["stats"]["evaluations"] != sum(r["requests"] for r in rows):
        raise ValueError("Native request count changed.")
    return rows, hits


def proof(inputs, receipts):
    spec, model, expr, case = inputs
    return shape_reduce.minimize(spec, case, lambda c: shape_cases.validate(spec, model, c),
                                 lambda c: shape_native.observe(spec, model, expr, c, receipts))


def capture(path):
    from minimize_native import NativeSession
    if path.suffix != ".zip" or path.exists() or path.with_suffix(".csv").exists():
        raise ValueError("Supply a fresh .zip and .csv stem.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NativeSession() as session:
        data = collect(session)
        rows, hits = score(data)
        data["proofs"] = {}
        for name, inputs in hits.items():
            receipts = Receipts(session=session)
            reduced = proof(inputs, receipts)
            data["proofs"][name] = dict(trace=reduced, receipts=receipts.used)
            print("Reduced", name, reduced["trace"]["minimal"], flush=True)
    data["total"] = session.metrics
    with ZipFile(path, "x", ZIP_DEFLATED) as out:
        out.writestr("receipts.json", json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    path.with_suffix(".csv").write_bytes(table(rows))
    print(sha256(path.read_bytes()).hexdigest())


def table(rows):
    buf = StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def verify(path=ARCHIVE):
    if path.resolve() == ARCHIVE.resolve() and sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Matrix receipt digest changed.")
    with ZipFile(path) as f:
        data = json.loads(f.read("receipts.json"))
    rows, hits = score(data)
    if table(rows) != path.with_suffix(".csv").read_bytes() or data["proofs"].keys() != hits.keys():
        raise ValueError("Changed matrix verdicts or proofs.")
    costs = data["stats"]["evaluations"]
    for name, inputs in hits.items():
        record = data["proofs"][name]
        receipts = Receipts(recorded=record["receipts"])
        rebuilt = proof(inputs, receipts)
        if (receipts.used != record["receipts"] or input_hash(rebuilt) != input_hash(record["trace"])
                or not rebuilt["trace"]["one_minimal"]):
            raise ValueError("Changed matrix reduction or incomplete receipt set.")
        costs += len(receipts.used)
    if costs != data["total"]["evaluations"]:
        raise ValueError("Inconsistent proof costs.")
    return data, rows


def report(data, name="scope_double"):
    """Show the complete fixed-budget run, with its first matrix witness at the top."""
    from probe import plan_risks
    entry = data["runs"][name]
    spec, expr = entry["spec"], entry["expression"]
    model = probe_schema.contract(spec)
    cases = panel.arms(spec, model)["mixed"]
    steps = []
    for case, call in zip(cases, entry["mixed"], strict=True):
        row = observe(spec, model, expr, case, lambda request: call["receipt"])
        row.setdefault("operator", "filter_only")
        steps.append(row)
    plan = dict(schema=spec, expression=expr, measure_name="Revenue · " + name,
                strategy="fixed_order", budget=len(cases))
    witness = data["proofs"][name]
    calls = entry["mixed"] + list(witness["receipts"].values())
    return probe_report.render(dict(plan=plan, steps=steps, receipts=calls, ranking=plan_risks(plan),
                                    reduction=witness["trace"], scope=None)).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--capture", type=Path, help="Collect into a NEW path using local Power BI")
    mode.add_argument("--check", action="store_true", help="Reconstruct all search and deletion trials offline")
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    data, rows = verify(args.capture or ARCHIVE)
    if args.check and report(data) != (HERE / "scope-double.html").read_bytes():
        raise ValueError("Changed offline matrix report.")
    print("Development fixtures only. Tabular", data["version"])
    for arm in ARMS:
        group = [r for r in rows if r["arm"] == arm]
        print(arm, sum(r["requests"] for r in group), "requests,",
              sum(r["cells"] for r in group), "returned cells,",
              f'{sum(r["native_ns"] for r in group) / 1e9:.3f}s in native calls, hits:',
              [r["name"] for r in group if r["filter_hits"] or r["matrix_hits"]])
    print("1-minimal matrix witnesses:", len(data["proofs"]))


if __name__ == "__main__":
    main()

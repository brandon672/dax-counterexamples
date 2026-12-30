"""Paired model check on an explicitly populated development star and public import census."""
import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parents[2] / "src"))

from axiom_study import Receipts
from context_axioms import IDLE
import context_external
from model_fidelity import import_model
import model_audit
import probe
import probe_schema
from request_identity import input_hash
import shape_cases
import shape_native


D1, D2 = "2025-06-01", "2025-06-02"
DEV = HERE / "retail.bim"
ARCHIVE = HERE / "retail.zip"
PUBLIC = ("AdvWorks1465.pbit", "AdvWorks1520v3.pbit", "AdventureWorks.bim")


def full(model):
    """Translate the whole physical fixture directly, with no dependency resolver."""
    return dict(
        schema={t["name"]: {c["name"]: c["dataType"] for c in t["columns"]} for t in model["tables"]},
        keys={"Sales": "ID", "Credits": "ID"}, measure_table="Sales",
        axes=dict(entity=["Store", "Shop"], date=["Calendar", "Day"]), axioms=[IDLE],
        relationships=[dict(fromTable=r["fromTable"], fromColumn=r["fromColumn"],
                            toTable=r["toTable"], toColumn=r["toColumn"], active=r["isActive"])
                       for r in model["relationships"]],
        measures=[dict(table=t["name"], **m) for t in model["tables"] for m in t["measures"]])


def ledger():
    return dict(
        Store=[dict(Shop=x, Region=y) for x, y in zip("ABC", ("North", "South", "West"))],
        Calendar=[dict(Day=d, Period="June") for d in (D1, D2)],
        Sales=[dict(ID=i, Shop=s, OrderDay=o, PaymentDay=p, Amount=v, Units=i, Note="fixture")
               for i, (s, o, p, v) in enumerate([("A", D1, D2, 20), ("A", D1, D1, 50), ("B", D2, D1, 30)], 1)],
        Credits=[dict(ID=1, Shop="A", Issued=D1, Value=5), dict(ID=2, Shop="B", Issued=D2, Value=8)])


def views(schema, expr, receipts):
    """Both arms share the same physical row IDs, join values and outer selections."""
    spec = dict(schema, query_axioms=[shape_cases.GROUPING, shape_cases.SUBTOTAL])
    model = probe_schema.contract(spec)
    source = ledger()
    tables = {t: [{k: row[k] for k in columns} for row in source[t]]
              for t, columns in spec["schema"].items()}
    steps = []
    for day in (D1, D2):
        case = dict(tables=tables, axiom=IDLE, left=dict(entities=["A", "B"], dates=[day]),
                    right=dict(entities=["A", "B", "C"], dates=[day]))
        pair = context_external.observe(spec, model, expr, case, receipts)
        for cell, side in zip(pair["cells"], ("left", "right"), strict=True):
            # observe validated native VALUES for both axes before returning.
            cell["members"] = probe_schema.effective(spec, tables, case[side])
        steps.append(pair)
    outer = dict(entities=["A", "B"], dates=[D1, D2])
    for layout in shape_cases.patterns(spec, model):
        case = shape_cases.build(spec, model, tables, outer, layout)
        steps.append(shape_native.observe(spec, model, expr, case, receipts))
    return steps


def compare(a, b):
    pairs = []
    for left, right in zip(a, b, strict=True):
        if left["state"] != "self_consistent" or right["state"] != "self_consistent":
            raise ValueError("Development rule failed or an execution did not succeed.")
        if left["axiom"] != right["axiom"] or left.get("groups") != right.get("groups"):
            raise ValueError("Mismatched layouts.")
        for x, y in zip(left["cells"], right["cells"], strict=True):
            if (x["error"] or y["error"] or x["actual"] != y["actual"] or
                    any(x.get(k) != y.get(k) for k in ("members", "selection", "scope", "rolled", "one")) or
                    any(x["visible_by_table"].get(k) != v for k, v in y["visible_by_table"].items())):
                raise ValueError("Value, members, visible IDs or grouping differ between model arms.")
            pairs.append(x["actual"])
    return pairs


def retail(receipts):
    raw = DEV.read_bytes()
    whole = full(json.loads(raw)["model"])
    projected = import_model(raw, DEV.name)
    rows = {}
    for node in projected["measures"]:
        if node["issues"]:
            raise ValueError(node["issues"])
        name, target = node["name"], node["schema"]
        # A proxy reads the named measure in the complete catalog. The smaller
        # model has the actual target body and only its dependency closure.
        original = views(dict(whole, measure_table=node["table"]), "[" + name + "]", receipts)
        reduced = views(target, node["expression"], receipts)
        rows[name] = dict(complete=original, reduced=reduced, values=compare(original, reduced))
    # A separate, deliberately wrong expression demonstrates the semantic cost
    # of losing context transition. It is never used by the model importer.
    wrong = views(projected["measures"][0]["schema"], "SUMX(VALUES(Store[Shop]), SUM(Sales[Amount]))", receipts)
    return dict(graph=model_audit.inventory(projected), rows=rows, inline_control=wrong)


def capture(path):
    from minimize_native import NativeSession
    if path.exists() or path.suffix != ".zip":
        raise ValueError("Provide a fresh .zip path.")
    with NativeSession() as session:
        receipts = Receipts(session=session)
        result = retail(receipts)
    data = dict(source=sha256(DEV.read_bytes()).hexdigest(), version=session.version,
                result=result, receipts=receipts.used, metrics=session.metrics)
    probe._write_zip(path, data)
    print(path, session.metrics, sha256(path.read_bytes()).hexdigest())


def replay(path=ARCHIVE):
    data = probe._read_zip(path)
    receipts = Receipts(recorded=data["receipts"])
    rebuilt = retail(receipts)
    if (data["source"] != sha256(DEV.read_bytes()).hexdigest() or
            input_hash(rebuilt) != input_hash(data["result"]) or receipts.used != data["receipts"]
            or len(receipts.used) != data["metrics"]["evaluations"]
            or any(r["result"]["version"] != data["version"] for r in receipts.used.values())):
        raise ValueError("Retail measurement or source changed.")
    return rebuilt


def verify():
    hashes = json.loads((HERE / "digests.json").read_text(encoding="utf-8"))
    archives = [HERE / (name + ".zip") for name in PUBLIC] + [ARCHIVE]
    if hashes != {p.name: sha256(p.read_bytes()).hexdigest() for p in archives}:
        raise ValueError("A committed model recording has changed.")
    reports = {}
    for name, path in zip(PUBLIC, archives[:-1], strict=True):
        reports[name] = model_audit.replay(probe._read_zip(path))
    return reports, replay()


def inventory(reports):
    out = StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["model", "table", "measure", "parsed", "reconstructable", "executed", "eligible",
                     "tested", "status", "distinct_outputs", "all_blank", "direct", "dependencies",
                     "tables", "columns", "relationships", "issues", "warnings"])
    for name, report in reports.items():
        for m in report["measures"]:
            links = [f"{r['fromTable']}[{r['fromColumn']}] -> {r['toTable']}[{r['toColumn']}]"
                     + (" active" if r["active"] else " inactive") for r in m["relationships"]]
            writer.writerow([name, *(m.get(k, "") for k in
                             ("table", "name", "parsed", "reconstructable", "executed", "eligible",
                              "tested", "status", "distinct_outputs", "all_blank")),
                             *(" | ".join(m[k]) for k in ("direct", "dependencies", "tables")),
                             " | ".join(f"{t}[{c}]" for t, c in m["columns"]), " | ".join(links),
                             " | ".join(m["issues"]), " | ".join(m["warnings"])])
    return out.getvalue().encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-retail", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.capture_retail:
        capture(args.capture_retail)
        replay(args.capture_retail)
        return
    reports, result = verify()
    if inventory(reports) != (HERE / "inventory.csv").read_bytes():
        raise ValueError("Changed model coverage or dependency inventory.")
    for name, report in reports.items():
        print(name, report["fidelity"])
    print("Retail measures", len(result["rows"]), "matched cells",
          sum(len(x["values"]) for x in result["rows"].values()))
    print("By Shop", result["rows"]["By Shop"]["values"][:2],
          "inline control", [c["actual"] for c in result["inline_control"][0]["cells"]])


if __name__ == "__main__":
    main()

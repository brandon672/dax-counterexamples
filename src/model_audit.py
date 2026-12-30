"""An offline-rebuildable census of local model measures on synthetic inputs."""
from hashlib import sha256
import json

from axiom_study import Receipts
from context_native import ENGINE
from model_fidelity import import_model
import pbi_import
import probe_schema
from request_identity import input_hash
import shape_cases
import shape_native


VERSION = "model-fidelity-v1"


def _keep(row, keys):
    return {k: row[k] for k in keys if k in row}


def catalog(data, filename):
    """Keep expression dependencies, never source queries, connection strings or role expressions."""
    doc, _ = pbi_import._read(data, filename, catalog_only=True)
    tables = []
    for table in doc["tables"]:
        t = _keep(table, ("name", "type", "dataCategory"))
        if "calculationGroup" in table:
            t["calculationGroup"] = {}
        t["columns"] = []
        for field in table.get("columns", []):
            col = _keep(field, ("name", "type", "dataType", "inferredDataType", "isKey"))
            if "expression" in field:
                col["expression"] = ""
            t["columns"].append(col)
        t["partitions"] = [dict(mode=p.get("mode"), source=dict(type=(p.get("source") or {}).get("type")))
                           for p in table.get("partitions", [])]
        t["measures"] = [_keep(m, ("name", "expression")) for m in table.get("measures", [])]
        tables.append(t)
    links = [_keep(r, ("fromTable", "fromColumn", "toTable", "toColumn", "type", "isActive",
                       "fromCardinality", "toCardinality", "crossFilteringBehavior", "securityFilteringBehavior",
                       "relyOnReferentialIntegrity", "joinOnDateBehavior")) for r in doc.get("relationships", [])]
    return dict(tables=tables, relationships=links,
                roles=[dict(tablePermissions=bool(r.get("tablePermissions"))) for r in doc.get("roles", [])],
                functions=[dict(name=f["name"]) for f in doc.get("functions", [])])


def inventory(graph):
    """Export graph edges without repeating DAX bodies for each ancestor."""
    result = []
    for m in graph["measures"]:
        row = {k: v for k, v in m.items() if k not in ("expression", "definition", "schema")}
        row["extracted"] = bool(m["expression"])
        row["reconstructable"] = m["schema"] is not None
        row["relationships"] = (m["schema"] or {}).get("relationships", [])
        result.append(row)
    return dict(fidelity=graph["fidelity"], measures=result)


def describe(report, *, detail=True):
    f = report["fidelity"]
    count = lambda k: "unmeasured" if f[k] is None else str(f[k])
    yield " · ".join(f"{k} {count(k)}" for k in
                     ("total", "extracted", "parsed", "reconstructable", "executed", "eligible", "tested"))
    if f["unsupported"]:
        yield "Unsupported by reason (overlap possible)  " + ", ".join(
            f"{k} {v}" for k, v in f["unsupported"].items())
    yield "Synthetic model only. Source equivalence and business correctness remain unverified."
    if detail:
        for m in report["measures"]:
            label = m.get("status") or ("Unsupported" if m["issues"] else "Projected")
            yield f"{m['table']}[{m['name']}]  {label}"
            for k in ("direct", "dependencies", "tables", "issues", "warnings"):
                if m[k]:
                    yield f"  {k}  " + ", ".join(m[k])
            if m["columns"]:
                yield "  fields  " + ", ".join(f"{t}[{c}]" for t, c in m["columns"])
            for r in m["relationships"]:
                state = "active" if r["active"] else "inactive"
                yield (f"  {r['fromTable']}[{r['fromColumn']}] -> {r['toTable']}[{r['toColumn']}]"
                       f"  {state}, {r['crossFilteringBehavior']}")


def comparisons(spec):
    """Exercise each axis once with nonzero, distinguishable amounts on both sides."""
    layout = dict(spec, query_axioms=[shape_cases.GROUPING])
    model = probe_schema.contract(layout)
    patterns = shape_cases.patterns(layout, model)
    keys = set(spec["keys"].items()) | {(r["fromTable"], r["fromColumn"]) for r in model["relationships"]}
    pairs = []
    for _, source in probe_schema.pool(layout, 41):
        choice = source["left"]
        axis = ("entities", "dates")[len(pairs)]
        if len(choice[axis]) < 2:
            continue
        for t in spec["keys"]:
            for i, row in enumerate(source["tables"][t], 1):
                for j, (c, kind) in enumerate(sorted(spec["schema"][t].items()), 1):
                    if ((t, c) in keys or c in spec.get("domains", {}).get(t, {})
                            or kind not in ("int64", "double", "decimal")):
                        continue
                    row[c] = 10 * i + j + len(pairs) + (0 if kind == "int64" else 0.25)
        case = shape_cases.build(layout, model, source["tables"], choice, patterns[len(pairs)])
        target = shape_cases.validate(layout, model, case)
        if all(probe_schema.visible(layout, case["tables"], target).values()):
            pairs.append((model, case, target))
            if len(pairs) == 2:
                return pairs
    return []


def check_rules(graph, rules):
    if not isinstance(rules, dict) or any(v != shape_cases.GROUPING for v in rules.values()):
        raise ValueError("Map exact target names to grouping_invariance in the census rules JSON.")
    if unknown := rules.keys() - {m["name"] for m in graph["measures"]}:
        raise ValueError("Unknown census measures: " + ", ".join(sorted(unknown)))


def run(graph, rules, evaluate):
    check_rules(graph, rules)
    report = inventory(graph)
    counts = report["fidelity"] = dict(report["fidelity"], executed=0, eligible=0, tested=0)
    for m, row in zip(graph["measures"], report["measures"], strict=True):
        row.update(status="Unsupported", eligible=False, tested=False, executed=False)
        if m["schema"] is None:
            continue
        spec, expr = m["schema"], m["expression"]
        prepared = comparisons(spec)
        if not prepared:
            row["status"] = "no_comparable_inputs"
            continue
        eligible = m["name"] in rules
        if eligible:
            spec = dict(spec, query_axioms=[shape_cases.GROUPING])
            counts["eligible"] += 1
            row["eligible"] = True
        row["observations"] = steps = []
        row["requests"] = []
        for model, case, target in prepared:
            req = shape_native._request(spec, model, expr, case, target)
            receipt = evaluate(req)
            row["requests"].append(input_hash(req))
            if receipt["input_sha256"] != row["requests"][-1] or receipt["result"]["engine"] != ENGINE:
                raise ValueError("Mismatched model receipt.")
            # Diagnostic placeholders on invalid definitions cannot earn execution credit.
            if receipt["result"]["definition_error"] is not None:
                row["status"] = "definition_error"
                break
            steps.append(shape_native.observe(spec, model, expr, case, lambda _: receipt,
                                              inspect_only=not eligible))
        if len(steps) != len(prepared):
            continue
        states = {s["state"] for s in steps}
        if "runtime_error" in states:
            row["status"] = "runtime_error"
            continue
        counts["executed"] += 1
        row["executed"] = True
        outputs = [c["actual"] for step in steps for c in step["cells"]]
        row.update(all_blank=all(v is None for v in outputs), distinct_outputs=len(set(outputs)))
        if eligible and states <= {"self_consistent", "metamorphic_violation"}:
            counts["tested"] += 1
            row.update(tested=True, status="metamorphic_violation" if "metamorphic_violation" in states
                       else "self_consistent")
        else:
            row["status"] = "execution_only"
    return report


def reconstruct(source):
    return import_model(json.dumps(source, ensure_ascii=False).encode(), "metadata.bim")


def capture(data, filename, rules, session):
    graph = import_model(data, filename)
    source = catalog(data, filename)
    if graph != reconstruct(source):
        raise ValueError("Projected catalog would change graph resolution.")
    receipts = Receipts(session=session)
    report = run(graph, rules, receipts)
    return dict(format=VERSION, source_sha256=sha256(data).hexdigest(), catalog=source, rules=rules,
                version=session.version, report=report, receipts=receipts.used)


def replay(data):
    if data["format"] != VERSION or not data["version"]:
        raise ValueError("Expected a model fidelity recording.")
    receipts = Receipts(recorded=data["receipts"])
    report = run(reconstruct(data["catalog"]), data["rules"], receipts)
    if (receipts.used != data["receipts"] or input_hash(report) != input_hash(data["report"])
            or any(r["result"]["version"] != data["version"] for r in receipts.used.values())):
        raise ValueError("Model inventory, observations, version or receipt set changed.")
    return report
